# Facts in fields, pull request 1: a request says its facts

**Design:** `docs/decisions/2026-12-13-facts-in-fields.md`

**Goal:** the engine reads no fact from words it wrote for a person, for requests. A request keeps `result`, `ask` and `handed_up` as fields; a saved checks reading keeps `verdict` and `failed`; a build request keeps `advised_by`. Each field is saved in the same write as its words, and the words are made from it. Old files get the fields once, from the engine itself. This plan covers only item 3 of the design (pull request 1), under the rule of items 1 and 2.

**Branch:** `feat/facts-in-fields`

**Whole feature:** `bash scripts/test-engine.sh && (cd engine && uv run ruff check muster tests) && node --test herdr/mods/forge/contract.test.js && bash hooks/glossary.test.sh`

Paths are from `engine/` unless they start with `docs/` or `hooks/`. Run every command from the worktree root. Never run pytest from the repository root.

## The names (every task repeats the ones it needs)

All of these live in `muster/decisions.py`, the module that owns a request (design item 2). No other file under `muster/` reads or writes the raw keys `handed_up`, `advised_by` or `verdict` (Task 7 holds that with a test). For `result`, `ask` and `failed` other records use the same names, so review checks those by eye.

| Fact | Saves the field and makes the words | Reads it |
|---|---|---|
| `result` (`merged`, `queued`, `delivered`) | `ended_as(result, outcome=None)` returns `{"result": ..., "outcome": ...}` | `result_of(req)` |
| `ask` (`root-cause`, `pipeline`, `blocked`, `build`) | `asked(ask, text, options, **more)` returns `{"ask": ..., "questions": [...]}`, header from `HEADERS` | `ask_of(req)` |
| `handed_up` | `hand_up(req, why, ans)` (one `update`, with `holder=None` and the lines of `orchestrator.lines`) | `handed_up(req)` |
| `verdict`, `failed` (in `runs/<id>/checks.json`) | `reading(req, pr, now=None)` (exists) | `verdict_of(req)` returns `(verdict, failed)` |
| `advised_by` | `lead(choice, by)` makes the line; `recommend` saves `advised_by` | `advised_by(req)` |

Also: `PENDING = ("open", "answered")`, `RESULTS`, `HEADERS`, `MERGED_OUTSIDE`, and the one-time step `carry_facts()` with its marker `FACTS_CARRIED = "facts-carried"`.

## Patterns and records followed

- `muster/carries.py` `carry()`: a one-time step with a marker file in the data dir, written only when every record was done; a busy run (`launcher.LaunchFailure`) leaves no marker. `carry_facts` copies it.
- `muster/states.py` `keep()`: a write of run.json under `states.lock(card)`. `carry_facts` writes the steps record the same way, with `runs.save_steps`.
- `tests/test_no_hermes.py`: a test that reads the source files of `muster/`. The key guard (Task 7) and the `PENDING` test (Task 2) copy it.
- `tests/test_state_walk.py`: the walk of every move. Task 7 runs it again with other words.
- `docs/decisions/2026-12-12-one-run-record-no-cards.md`: no fact has a second copy, and old records stay readable.
- `docs/learnings.md` lines 268 (gate on the key, not on falsiness), 654 and 911 (write a key only when the record lacks it, and keep a `null`), 662 (list every member of a tuple of saved outcomes: `sendback.SENT` has three), 667 (grep every writer of a key into saved data: requests, `checks.json` and run.json's steps record), 917 (each carried field is checked by its reader), 919 (the carry runs before the loop over the runs), 941 (read each pattern of the finished plan back, and see each guard fail once), 944 (prove a one-time read on copied real records).

## Where the code did not match the brief

- `pipeline.json` no longer exists: a run's steps record is run.json's `"pipeline_state"` (`pipeline.load`, `runs.save_steps`). So `carry_facts` adds `asking.ask` in each `runs/<id>/run.json`.
- The keys `handed_up` and `verdict` are already used by two other records: `pipeline.py` writes `"handed_up"` into each `orchestrator.jsonl` line and reads it back (3 times), and `pipeline.py` and `release.py` name `"verdict"` for the steps record and for a finding (10 times). The guard counts those uses exactly, so a new one fails.

## Task 1

**`result`: a request says what its end did**

**Exists because:** `states.build_fact`, `states.queue_ended` and `sendback.arrived` read "merged", "queued" and "delivered" from the first words of an outcome, so a change of wording moves a run to the wrong state (a Full access merge, `Merged PR #3`, already reads as sent-back).

**Model:** opus

**Files:** `muster/decisions.py`, `muster/states.py`, `muster/sendback.py`, `muster/effects.py`; tests `tests/test_states.py`, `tests/test_sendback.py`, `tests/test_decisions.py`, `tests/test_track_merge.py`, `tests/test_state_walk.py`, `tests/test_orchestrator_build.py`, `tests/test_moves_pipeline.py`, `tests/test_conflicts.py`, `tests/test_revision_retry.py`, `tests/test_runs.py`, `tests/test_release.py`.

**Interfaces it gives:** in `muster/decisions.py`: `RESULTS = ("merged", "queued", "delivered")`, `ended_as(result, outcome=None)` (returns `{"result": result, "outcome": outcome}`; `outcome` defaults to `QUEUED` for `queued` and to `DELIVERED` for `delivered`; raises `ValueError` for a result not in `RESULTS` and not `None`, or for a missing outcome), `result_of(req)` (`req.get("result")`), and `MERGED_OUTSIDE` (the words of a merge made outside muster, with `{url}`). Every later task uses these names. Keep `sendback.SENT`: Task 6 deletes it.

### Step 1: the failing tests

In `tests/test_states.py`, replace this line of the list `BUILD`:

```python
    ("done", {"outcome": "✅ Merged x"}, "merged"), ("done", {"outcome": "⏳ Merge queued x"}, "queued"),
```

with:

```python
    ("done", {"result": "merged", "outcome": "x"}, "merged"), ("done", {"result": "queued", "outcome": "x"}, "queued"),
    ("done", {"outcome": "✅ Merged x"}, "sent-back"),  # words with no result field say nothing
```

In the same file, replace:

```python
@pytest.mark.parametrize("requests", [[], [{"id": "r1", "status": "done", "outcome": "✅ Merged x"}]])
```

with:

```python
@pytest.mark.parametrize("requests", [[], [{"id": "r1", "status": "done", "result": "merged"}],
                                      [{"id": "r1", "status": "done", "outcome": "⏳ Merge queued\nx"}]])
```

and add this test right after `test_queue_ended_moves_nothing_without_a_queued_build_request`:

```python
def test_queue_ended_ends_the_queued_request_with_no_result(monkeypatch):
    req = {"id": "r1", "status": "done", "result": "queued", "outcome": "x"}
    monkeypatch.setattr(decisions, "for_run_card", lambda card, kind: [req])
    monkeypatch.setattr(decisions, "skipped_pipeline", lambda card: None)
    moved = []
    monkeypatch.setattr(states, "move", lambda card, to, args, names: moved.append((to, args["end"], names)))
    states.queue_ended("c", {"state": "CLOSED"})
    assert moved == [("finished", [["r1", ["done"], "failed",
                                    {"result": None, "outcome": "Merge queued, then GitHub did not merge it"}]],
                      ["end_request"])]
```

In `tests/test_sendback.py`, replace:

```python
def req(kind="feedback", status="done", outcome=sendback.DELIVERED, head="old", at=1):
    return {"kind": kind, "status": status, "outcome": outcome, "head": head, "created_at": at}


@pytest.mark.parametrize("outcome", [sendback.DELIVERED, "✓ Feedback delivered · revision pending", "Sent ✓"])
def test_every_outcome_a_delivered_send_back_ever_had_counts(outcome):
    assert sendback.arrived(req(outcome=outcome))
```

with:

```python
def req(kind="feedback", status="done", result="delivered", head="old", at=1):
    return {"kind": kind, "status": status, "result": result, "outcome": "words", "head": head, "created_at": at}


def test_a_delivered_send_back_is_read_from_its_result():
    assert sendback.arrived(req())
    assert not sendback.arrived({**req(), "result": None, "outcome": sendback.DELIVERED})  # the words say nothing
```

and replace:

```python
    unsent = [req(outcome="Not sent"), req(status="open", outcome=None), req(status="failed"), req(kind="build")]
```

with:

```python
    unsent = [req(result=None), req(status="open", result=None), req(status="failed"), req(kind="build")]
```

`pytest` is still used by the last test of that file; keep its import.

In `tests/test_decisions.py`, replace:

```python
    assert state(rid) == ("done", "⏳ Merge queued\nGitHub merges it once its checks pass; not merged yet.")
```

with:

```python
    assert state(rid) == ("done", "⏳ Merge queued\nGitHub merges it once its checks pass; not merged yet.")
    assert decisions.result_of(decisions.load(rid)) == "queued"
```

replace:

```python
    assert status == "done" and outcome.startswith("✅ Merged\nMerged into main, as reviewed. Activation not verified")
```

with:

```python
    assert status == "done" and outcome.startswith("✅ Merged\nMerged into main, as reviewed. Activation not verified")
    assert decisions.result_of(decisions.load(rid)) == "merged"
```

and add at the end of the file:

```python
def test_ended_as_saves_the_result_with_its_words():
    assert decisions.ended_as("queued") == {"result": "queued", "outcome": decisions.QUEUED}
    assert decisions.ended_as("delivered") == {"result": "delivered", "outcome": decisions.DELIVERED}
    assert decisions.ended_as("merged", "✅ Merged\nx") == {"result": "merged", "outcome": "✅ Merged\nx"}
    assert decisions.ended_as(None, "Not sent") == {"result": None, "outcome": "Not sent"}
    for wrong in (("sent-back", "x"), ("merged", None)):  # no such result; merged has no fixed words
        with pytest.raises(ValueError):
            decisions.ended_as(*wrong)
    assert decisions.result_of({"outcome": "✅ Merged\nx"}) is None
    assert decisions.result_of({"result": "merged"}) == "merged"
```

In `tests/test_track_merge.py`, replace:

```python
    assert code == 0 and done["status"] == "done" and done["outcome"] == "Merged PR #3"
```

with:

```python
    assert code == 0 and done["status"] == "done" and done["outcome"] == "Merged PR #3"
    assert decisions.result_of(done) == "merged"  # saved for #453; nothing reads it for a Full access run yet
```

In `tests/test_state_walk.py`, replace:

```python
    assert state_of(ship["card"]) == "merged"
    assert req["status"] == "done" and req["outcome"].startswith("✅ Merged")
```

with:

```python
    assert state_of(ship["card"]) == "merged"
    assert req["status"] == "done" and decisions.result_of(req) == "merged"
```

replace:

```python
    assert req["status"] == "done" and req["outcome"] in sendback.SENT  # the feedback reached the agent
```

with:

```python
    assert req["status"] == "done" and decisions.result_of(req) == "delivered"  # the feedback reached the agent
```

replace:

```python
    assert req["answer"] == {"action": "merge", "by": "orchestrator"} and req["outcome"].startswith("✅ Merged")
```

with:

```python
    assert req["answer"] == {"action": "merge", "by": "orchestrator"} and decisions.result_of(req) == "merged"
```

and replace:

```python
    assert state_of(p["card"]) == "merged" and states.stored(p["card"])["name"] == "merged"
```

with:

```python
    assert state_of(p["card"]) == "merged" and states.stored(p["card"])["name"] == "merged"
    assert decisions.result_of(builds(p)[0]) == "merged"  # effects.note_merged's request, the newest
```

(`sendback` stays imported there: `test_revising_to_finished_with_no_new_commit` uses `sendback.state`.)

In `tests/test_orchestrator_build.py`, replace the helper:

```python
def executes(p, monkeypatch, outcome):
    def execute(rid, boot=""):
        p["executed"].append(rid)
        if outcome.startswith("✅ Merged"):
            p["github"] = "MERGED"
        decisions.transition(rid, ("answered",), "done", outcome=outcome)
    monkeypatch.setattr(decisions, "execute", execute)
```

with:

```python
def executes(p, monkeypatch, result):
    """decisions.execute ends the request with result (decisions.ended_as): merged or delivered."""
    def execute(rid, boot=""):
        p["executed"].append(rid)
        if result == "merged":
            p["github"] = "MERGED"
        decisions.transition(rid, ("answered",), "done", **decisions.ended_as(result, f"ended {result}"))
    monkeypatch.setattr(decisions, "execute", execute)
```

Then, in the same file, replace every occurrence (use replace-all):
- `executes(yb, monkeypatch, "✅ Merged by itself\nx")` with `executes(yb, monkeypatch, "merged")` (3 places);
- `executes(yb, monkeypatch, sorted(sendback.SENT)[0])` with `executes(yb, monkeypatch, "delivered")` (7 places);
- `outcome=sorted(sendback.SENT)[0]` with `**decisions.ended_as("delivered")` (3 places).

Then delete the line `import muster.sendback as sendback` from that file: nothing uses it any more (ruff F401).

Other tests end a request with the words alone. After this task the words say nothing, so each must end its request through `decisions.ended_as`:

In `tests/test_decisions.py`, replace:

```python
    for outcome in ("Sent ✓", "Sent ✓", "Not sent"):
        rid = decisions.create("feedback", "t_1")["id"]
        decisions.transition(rid, ("open",), "done", outcome=outcome)
```

with:

```python
    for ended in (decisions.ended_as("delivered"), decisions.ended_as("delivered"), decisions.ended_as(None, "Not sent")):
        rid = decisions.create("feedback", "t_1")["id"]
        decisions.transition(rid, ("open",), "done", **ended)
```

and replace:

```python
    from muster import sendback

    cycles = []
    monkeypatch.setattr(decisions, "review_card", lambda run_card, url, head, cycle, again=False: cycles.append(cycle))
    fb = decisions.create("feedback", "t_1", run=world.run_dict, pr=URL, head=HEAD)
    decisions.transition(fb["id"], ("open",), "done", outcome=sendback.DELIVERED)  # one delivered send-back
```

with:

```python
    cycles = []
    monkeypatch.setattr(decisions, "review_card", lambda run_card, url, head, cycle, again=False: cycles.append(cycle))
    fb = decisions.create("feedback", "t_1", run=world.run_dict, pr=URL, head=HEAD)
    decisions.transition(fb["id"], ("open",), "done", **decisions.ended_as("delivered"))  # one delivered send-back
```

In `tests/test_moves_pipeline.py`, replace `executes(yb, monkeypatch, "✅ Merged by itself\nx")` with `executes(yb, monkeypatch, "merged")` (1 place; `executes` is the helper of `tests/test_orchestrator_build.py` changed above).

In `tests/test_conflicts.py` and in `tests/test_revision_retry.py`, replace `decisions.transition(rid, ("open",), "done", outcome=decisions.DELIVERED)` with `decisions.transition(rid, ("open",), "done", **decisions.ended_as("delivered"))` (1 place in each file).

In `tests/test_runs.py`, in the helper `sent_back`, replace `decisions.transition(rid, ("open",), "done", outcome="Sent ✓")` with `decisions.transition(rid, ("open",), "done", **decisions.ended_as("delivered"))` (1 place).

In `tests/test_release.py`, in the helper `merged_request`, replace `decisions.create("build", card, status="done", outcome="✅ Merged")` with `decisions.create("build", card, status="done", **decisions.ended_as("merged", "✅ Merged"))` (1 place).

Then run `grep -rnE 'outcome="(✅ Merged|⏳|Sent ✓)|outcome=(sendback|decisions)\.DELIVERED' engine/tests`. It must print only `tests/test_status.py` (its request is drawn, and no code reads its result). Any other line is a test that ends a request with the words alone: change it the same way.

Run the Verify command below: the new and changed tests fail (`AttributeError` for `ended_as` and `result_of`, and the reads of words).

### Step 2: the implementation

In `muster/decisions.py`, after the line:

```python
OPENED = ("asked", "pane", "stalled", "note", "idle", "step", "build", "conflicts")
```

add:

```python
RESULTS = ("merged", "queued", "delivered")  # a request's result: what its end did; no key or None for any other end


def ended_as(result, outcome=None):
    """The fields that end a request with result (one of RESULTS, or None) and its outcome, saved in one write. The
    words are the caller's, or the fixed sentence of queued and delivered. Every writer of those ends calls this, and
    result_of reads the field: no code reads the words (docs/decisions/2026-12-13-facts-in-fields.md)."""
    if result is not None and result not in RESULTS:
        raise ValueError(f"no such result: {result!r}")
    if outcome is None:
        outcome = {"queued": QUEUED, "delivered": DELIVERED}.get(result)
    if outcome is None:
        raise ValueError(f"the end {result!r} needs its words")
    return {"result": result, "outcome": outcome}


def result_of(req):
    """What the request's end did: merged, queued or delivered (ended_as), else None."""
    return req.get("result")
```

Replace:

```python
QUEUED = "⏳ Merge queued\nGitHub merges it once its checks pass; not merged yet."
```

with:

```python
QUEUED = "⏳ Merge queued\nGitHub merges it once its checks pass; not merged yet."
MERGED_OUTSIDE = "✅ Merged outside muster\n{url} was merged on GitHub, not by muster."  # effects.note_merged's words
```

In `_merge`, replace:

```python
                transition(rid, ("executing",), "done", outcome=f"Merged {progress.pr_name(req['pr'])}")
```

with:

```python
                transition(rid, ("executing",), "done", **ended_as("merged", f"Merged {progress.pr_name(req['pr'])}"))
```

and replace:

```python
            settled(req, ("executing",), "done", {"outcome": merged(req, *activate(req, head, run["repo"]), head)},
                    "merged", merging(req["run_card"]))
```

with:

```python
            settled(req, ("executing",), "done", ended_as("merged", merged(req, *activate(req, head, run["repo"]), head)),
                    "merged", merging(req["run_card"]))
```

The text `transition(rid, ("executing",), "done", outcome=QUEUED)` is in the file twice (`_merge` and `_recover`). Replace both (replace-all) with `transition(rid, ("executing",), "done", **ended_as("queued"))`.

In `_recover`, replace:

```python
            settled(req, ("executing",), "done", {"outcome": merged(req, *activate(req, head), head)}, "merged",
                    merging(req["run_card"]))
```

with:

```python
            settled(req, ("executing",), "done", ended_as("merged", merged(req, *activate(req, head), head)), "merged",
                    merging(req["run_card"]))
```

In `delivered`, replace:

```python
        ends = [[src, ["executing"], "done", {"outcome": DELIVERED, "resolved": req.get("resolved")}]]
    return settled(req, froms, "done", {"outcome": DELIVERED}, "revising", ("recommended", "finished"),  # finished > revising, deciding-merge > revising
```

with:

```python
        ends = [[src, ["executing"], "done", {**ended_as("delivered"), "resolved": req.get("resolved")}]]
    return settled(req, froms, "done", ended_as("delivered"), "revising", ("recommended", "finished"),  # finished > revising, deciding-merge > revising
```

In `_feedback_from_build`, replace:

```python
    fb = made[0]
    if fb["status"] == "done":
        outcome = fb.get("outcome")
```

with:

```python
    fb, result = made[0], None
    if fb["status"] == "done":  # the build request says delivered only when its send did
        outcome, result = fb.get("outcome") or "", result_of(fb)
```

and replace:

```python
    settled(req, ("executing",), "done", {"outcome": outcome, "resolved": text}, "finished", ("recommended",))
```

with:

```python
    settled(req, ("executing",), "done", {**ended_as(result, outcome), "resolved": text}, "finished", ("recommended",))
```

In `muster/states.py`, in `build_fact`, replace:

```python
    outcome = r.get("outcome") or ""
    # ponytail: a request keeps no field for "merged"; the outcome's first words are the only record (issue #388)
    if outcome.startswith("✅ Merged"):
        return "merged"
    if outcome.startswith("⏳ Merge queued"):
        return "queued"
```

with:

```python
    from . import decisions  # lazy: see facts

    result = decisions.result_of(r)
    if result in ("merged", "queued"):
        return result
```

In `queue_ended`, replace:

```python
                if r["status"] == "done" and (r.get("outcome") or "").startswith("⏳ Merge queued")), None)
    if req is None:
        return
    end = [[req["id"], ["done"], "failed", {"outcome": "Merge queued, then GitHub did not merge it"}]]
```

with:

```python
                if r["status"] == "done" and decisions.result_of(r) == "queued"), None)
    if req is None:
        return
    end = [[req["id"], ["done"], "failed", decisions.ended_as(None, "Merge queued, then GitHub did not merge it")]]
```

In `muster/sendback.py`, replace:

```python
def arrived(req):
    """Whether this request ended with the feedback at the agent. A build request ends with its send's outcome."""
    return req["status"] == "done" and req.get("outcome") in SENT
```

with:

```python
def arrived(req):
    """Whether this request ended with the feedback at the agent: its result (decisions.result_of) is delivered. A build
    request ends with its send's result."""
    from . import decisions  # lazy: decisions imports this module

    return req["status"] == "done" and decisions.result_of(req) == "delivered"
```

In `muster/effects.py`, in `note_merged`, replace:

```python
                           outcome=f"✅ Merged outside muster\n{args['url']} was merged on GitHub, not by muster.")
```

with:

```python
                           **decisions.ended_as("merged", decisions.MERGED_OUTSIDE.format(url=args["url"])))
```

and in its docstring replace `then a done build request (id decisions.move_rid, so a replay finds it) says merged.` with `then a done build request (id decisions.move_rid, so a replay finds it) has the result merged (decisions.ended_as).`

**Verify:** `bash scripts/test-engine.sh tests/test_states.py tests/test_sendback.py tests/test_decisions.py tests/test_track_merge.py tests/test_state_walk.py tests/test_orchestrator_build.py tests/test_outside.py tests/test_release_decisions.py tests/test_orchestrator_merge.py tests/test_moves_pipeline.py tests/test_conflicts.py tests/test_revision_retry.py tests/test_runs.py tests/test_release.py`

## Task 2

**`PENDING`: one name for "asked, and no step has taken it"**

**Exists because:** ten reads and nine writes spell out `("open", "answered")`; one that drifts (a third status added in one place) splits what "pending" means.

**Model:** sonnet

**Files:** `muster/decisions.py`, `muster/status.py`, `muster/progress.py`, `muster/conflicts.py`, `muster/inbox.py`, `muster/adhoc.py`, `muster/pipeline.py`, `muster/cleanup.py`, `muster/bridge.py`, `muster/release.py`, `muster/effects.py`; test `tests/test_decisions.py`.

**Interfaces it gives:** `decisions.PENDING = ("open", "answered")`. `decisions.OPEN` (three statuses), the four statuses in `track.py` `ask_merge` and `states.BUILD` mean other things and stay as they are. Task 1 gave `decisions.ended_as` and `decisions.result_of`; this task does not use them.

### Step 1: the failing test

In `tests/test_decisions.py`, change the first imports from:

```python
import json
import threading

import pytest
```

to:

```python
import json
import re
import threading
from pathlib import Path

import pytest
```

and add at the end of the file:

```python
def test_pending_is_the_one_name_of_asked_and_not_taken():
    """decisions.PENDING is the one copy of the pair: no module under muster/ spells it out again."""
    pair = re.compile(r"""["']open["'],\s*["']answered["']\s*[)\]]""")
    root = Path(decisions.__file__).parent
    found = [f"{path.name}:{n}" for path in sorted(root.rglob("*.py"))
             for n, line in enumerate(path.read_text().splitlines(), 1)
             if pair.search(line) and not line.startswith("PENDING = ")]
    assert decisions.PENDING == ("open", "answered") and not found, found
```

Run the Verify command: this test fails (`AttributeError`; with `PENDING` alone, the list of every file and line that spells the pair).

### Step 2: the implementation

In `muster/decisions.py`, replace:

```python
OPEN = ("open", "answered", "executing")
```

with:

```python
OPEN = ("open", "answered", "executing")
PENDING = ("open", "answered")  # asked, and no step has taken it yet: the reads and the from-statuses of transition
```

Then, in each of these files, replace every occurrence (replace-all) of the exact text `("open", "answered")` with `decisions.PENDING`. Each file already imports `decisions` (at the top, or inside the function: `progress.build_request` and `effects.note_merged` have their own `from . import decisions`):

- `muster/status.py` (1 place, `for_run_card` loop near line 116)
- `muster/progress.py` (1, `build_request`)
- `muster/conflicts.py` (1, line 219)
- `muster/inbox.py` (1, line 193)
- `muster/adhoc.py` (2, lines 649 and 662)
- `muster/pipeline.py` (2, lines 1649 and 2044)
- `muster/cleanup.py` (1, line 782)
- `muster/bridge.py` (1, line 146)
- `muster/release.py` (6, lines 249, 336, 488, 506, 810 and 1574)
- `muster/effects.py` (2, lines 103 and 104)

Then the three places that spell the pair another way.

In `muster/conflicts.py`, replace:

```python
    asks = [[r["id"], ["open", "answered"], "stale", {"outcome": GONE}]
```

with:

```python
    asks = [[r["id"], list(decisions.PENDING), "stale", {"outcome": GONE}]
```

In `muster/adhoc.py`, replace:

```python
    if blocked_questions(run["card"], "open", "answered"):
```

with:

```python
    if blocked_questions(run["card"], *decisions.PENDING):
```

and replace:

```python
    asked = blocked_questions(card, "open", "answered")
```

with:

```python
    asked = blocked_questions(card, *decisions.PENDING)
```

Run `grep -rnE "[\"']open[\"'], *[\"']answered[\"'] *[])]" engine/muster`: it prints only the `PENDING = ` line.

**Verify:** `bash scripts/test-engine.sh tests/test_decisions.py tests/test_blocked_request.py tests/test_conflicts.py tests/test_release.py tests/test_inbox.py tests/test_bridge.py tests/test_status.py tests/test_progress.py tests/test_outside.py tests/test_cleanup.py tests/test_pipeline_bug.py`

## Task 3

**`ask`: which question a request is**

**Exists because:** the pipeline finds its root-cause, pipeline and blocked questions, and `orchestrator.TABLE` picks who answers, by comparing the header a person reads ("Root cause", "Pipeline", "Blocked", "Build"); a change of those words loses the question or gives it to the wrong answerer.

**Model:** opus

**Files:** `muster/decisions.py`, `muster/orchestrator.py`, `muster/pipeline.py`, `muster/adhoc.py`, `muster/progress.py`, `muster/track.py`; tests `tests/test_decisions.py`, `tests/test_orchestrator.py`, `tests/test_progress.py`, `tests/test_pipeline_loop.py`, `tests/test_orchestrator_answer.py`, `tests/test_orchestrator_hold.py`, `tests/test_blocked_request.py`, `tests/test_blocked_revision.py`.

**Interfaces:** it uses `decisions.PENDING = ("open", "answered")` (Task 2). It gives, in `muster/decisions.py`:
- `HEADERS = {"root-cause": "Root cause", "pipeline": "Pipeline", "blocked": "Blocked", "build": "Build"}`: the words a person reads for each `ask`.
- `asked(ask, text, options, **more)`: returns `{"ask": ask, "questions": [{"text": text, **more, "header": HEADERS[ask], "multi": False, "options": options}]}`, spread into a request that muster makes.
- `ask_of(req)`: `req.get("ask")`.
- run.json's steps record keeps `asking["ask"]` in place of `asking["header"]`.
- `orchestrator.TABLE` is keyed by `(ask, class)`; `orchestrator.may_ask(mode_, ask, klass)` and `orchestrator.may(mode_, ask, klass, choice)`; `pipeline.holds(run, state, ask, klass)`.
- The constants `pipeline.QUESTION_HEADER`, `pipeline.ROOT_HEADER`, `pipeline.BUILD_HEADER` and `adhoc.BLOCKED_HEADER` are deleted.

A Release request already says which question it is in `release["ask"]` (`release.question`: `release`, `waiting` or `not-live`); `progress.needs` reads that.

### Step 1: the failing tests

In `tests/test_decisions.py`, add at the end:

```python
def test_asked_saves_the_ask_and_makes_the_header_from_it():
    got = decisions.asked("root-cause", "Why?", [{"label": "Fix it", "description": ""}], own_pick="Fix it")
    assert got == {"ask": "root-cause", "questions": [{"text": "Why?", "own_pick": "Fix it", "header": "Root cause",
                                                        "multi": False,
                                                        "options": [{"label": "Fix it", "description": ""}]}]}
    assert decisions.ask_of(got) == "root-cause"
    assert decisions.ask_of({"questions": [{"header": "Root cause"}]}) is None  # the header says nothing
```

In `tests/test_orchestrator.py`, replace:

```python
    assert [key for key in keys if orchestrator.may_ask("auto", *key)] == [("Pipeline", "stuck")]
    assert all(orchestrator.may_ask("yolo", *key) for key in keys) and len(keys) == 4
    assert not orchestrator.may("yolo", "Root cause", None, "Roll back")
    assert not orchestrator.may("auto", "Pipeline", "plan", "Retry")
    assert orchestrator.may("yolo", "Build", None, "merge")
```

with:

```python
    assert [key for key in keys if orchestrator.may_ask("auto", *key)] == [("pipeline", "stuck")]
    assert all(orchestrator.may_ask("yolo", *key) for key in keys) and len(keys) == 4
    assert not orchestrator.may("yolo", "root-cause", None, "Roll back")
    assert not orchestrator.may("auto", "pipeline", "plan", "Retry")
    assert orchestrator.may("yolo", "build", None, "merge")
```

In `tests/test_progress.py`, replace:

```python
@pytest.mark.parametrize("header, what", [("Release", "release"), ("Root cause", "root cause"), ("Not live", "not live"),
                                          ("Pipeline", "question")])
def test_a_held_question_is_named_by_what_it_asks(header, what):
    assert [w for _, w in progress.needs([ask("a", header, held=True)])[L]] == [what]
```

with:

```python
@pytest.mark.parametrize("fields, what", [
    ({"release": {"ask": "release"}}, "release"), ({"release": {"ask": "waiting"}}, "release"),
    ({"ask": "root-cause"}, "root cause"), ({"ask": "root-cause", "release": {"ask": "not-live"}}, "root cause"),
    ({"release": {"ask": "not-live"}}, "not live"), ({"ask": "pipeline"}, "question"), ({"ask": "blocked"}, "question"),
    ({}, "question")])
def test_a_held_question_is_named_by_what_it_asks(fields, what):
    """By its ask or its release's ask, never by its header: these all say "Root cause"."""
    assert [w for _, w in progress.needs([ask("a", "Root cause", held=True, **fields)])[L]] == [what]
```

In `tests/test_pipeline_loop.py`, replace:

```python
    assert req["questions"][0]["header"] == pipeline.QUESTION_HEADER
```

with:

```python
    assert decisions.ask_of(req) == "pipeline" and req["questions"][0]["header"] == decisions.HEADERS["pipeline"]
```

(`decisions` is imported there already: `requests()` uses it.)

In `tests/test_orchestrator_answer.py`, replace:

```python
    monkeypatch.setitem(orchestrator.TABLE, ("Pipeline", "stuck"), {"auto": ("Retry",)})
```

with:

```python
    monkeypatch.setitem(orchestrator.TABLE, ("pipeline", "stuck"), {"auto": ("Retry",)})
```

and replace:

```python
    assert pipeline.applied(req, {"header": pipeline.ROOT_HEADER}) == {
```

with:

```python
    assert pipeline.applied(req, {"ask": "root-cause"}) == {
```

In `tests/test_orchestrator_hold.py`, replace:

```python
    assert pipeline.holds(run(auto), state(auto), "Pipeline", "stuck") == (
```

with:

```python
    assert pipeline.holds(run(auto), state(auto), "pipeline", "stuck") == (
```

In `tests/test_blocked_request.py`, replace:

```python
            if r["questions"][0]["header"] == adhoc.BLOCKED_HEADER and status_ in (None, r["status"])]
```

with:

```python
            if decisions.ask_of(r) == "blocked" and status_ in (None, r["status"])]
```

In `tests/test_blocked_revision.py`, replace:

```python
            if r["questions"][0]["header"] == adhoc.BLOCKED_HEADER and (not status or r["status"] in status)]
```

with:

```python
            if decisions.ask_of(r) == "blocked" and (not status or r["status"] in status)]
```

(Both files import `decisions` and still use `adhoc` elsewhere; if ruff reports `adhoc` unused in one, delete it from that import line.)

Run the Verify command: the new and changed tests fail.

### Step 2: the implementation

In `muster/decisions.py`, after the function `result_of` (Task 1), add:

```python
# A request's ask: which question it is. Code reads the ask (ask_of); a person reads the header made from it.
HEADERS = {"root-cause": "Root cause", "pipeline": "Pipeline", "blocked": "Blocked", "build": "Build"}


def asked(ask, text, options, **more):
    """The ask of a request that muster makes, and its one question, whose header is made from the ask. more: other keys
    of the question (own_pick)."""
    return {"ask": ask, "questions": [{"text": text, **more, "header": HEADERS[ask], "multi": False, "options": options}]}


def ask_of(req):
    """Which question the request is (a key of HEADERS), or None for one that muster did not make with asked."""
    return req.get("ask")
```

In `recommend`, replace:

```python
                 questions=[{"text": text, "header": "Build", "multi": False,
                             "options": [{"label": labels[a], "description": ""} for a in order]}],
```

with:

```python
                 **asked("build", text, [{"label": labels[a], "description": ""} for a in order]),
```

In `fresh_request`, replace:

```python
        "actions", "choices", "questions", "recommended", "hints", "release") if k in req}
```

with:

```python
        "actions", "choices", "ask", "questions", "recommended", "hints", "release") if k in req}
```

In `muster/orchestrator.py`, replace:

```python
TABLE = {  # (question header, class) -> {mode: the choices the orchestrator may give}
    ("Pipeline", "stuck"): {"auto": PIPELINE, "yolo": PIPELINE},
    ("Pipeline", "plan"): {"yolo": PIPELINE},
    ("Root cause", None): {"yolo": ("Fix it", "Leave it")},  # never Roll back
    ("Build", None): {"yolo": ("merge", "send-back", "nothing")},
}
```

with:

```python
TABLE = {  # (the question's ask, decisions.HEADERS, and its class) -> {mode: the choices the orchestrator may give}
    ("pipeline", "stuck"): {"auto": PIPELINE, "yolo": PIPELINE},
    ("pipeline", "plan"): {"yolo": PIPELINE},
    ("root-cause", None): {"yolo": ("Fix it", "Leave it")},  # never Roll back
    ("build", None): {"yolo": ("merge", "send-back", "nothing")},
}
```

and replace:

```python
def may_ask(mode_, header, klass):
    """Whether a question with this header and class goes to the orchestrator first at this mode."""
    return bool(TABLE.get((header, klass), {}).get(mode_))


def may(mode_, header, klass, choice):
```

with:

```python
def may_ask(mode_, ask, klass):
    """Whether a question that asks this (its ask) and of this class goes to the orchestrator first at this mode."""
    return bool(TABLE.get((ask, klass), {}).get(mode_))


def may(mode_, ask, klass, choice):
```

and in `may`, replace:

```python
    return choice in TABLE.get((header, klass), {}).get(mode_, ())
```

with:

```python
    return choice in TABLE.get((ask, klass), {}).get(mode_, ())
```

In `muster/pipeline.py`:

1. Delete the line `QUESTION_HEADER = "Pipeline"` (near line 57), the line `ROOT_HEADER = "Root cause"` (near line 74), and the line `BUILD_HEADER = "Build"` (near line 2440).

2. Replace:

```python
        if state["verdict"]["clean"] and orchestrator.may_ask(orchestrator.mode(run), BUILD_HEADER, None):
```

with:

```python
        if state["verdict"]["clean"] and orchestrator.may_ask(orchestrator.mode(run), "build", None):
```

3. In `ask_root_cause` (Task 2 already turned its `("open", "answered")` into `decisions.PENDING`; the block below is the file after Task 2), replace:

```python
                    and r["status"] in decisions.PENDING and r["questions"][0].get("header") == ROOT_HEADER), None)
```

with:

```python
                    and r["status"] in decisions.PENDING and decisions.ask_of(r) == "root-cause"), None)
```

replace:

```python
            held, note = holds(run, state, ROOT_HEADER, None) if not deploy else (False, None)
```

with:

```python
            held, note = holds(run, state, "root-cause", None) if not deploy else (False, None)
```

and replace:

```python
                "questions": [{"text": text, "own_pick": pick, "header": ROOT_HEADER, "multi": False, "options": options}],
```

with:

```python
                **decisions.asked("root-cause", text, options, own_pick=pick),
```

4. In `stop`, replace:

```python
    held, note = holds(run, state, QUESTION_HEADER, klass)
```

with:

```python
    held, note = holds(run, state, "pipeline", klass)
```

replace:

```python
                and r["status"] == "open" and r["questions"][0].get("header") == QUESTION_HEADER), None)
```

with:

```python
                and r["status"] == "open" and decisions.ask_of(r) == "pipeline"), None)
```

and replace:

```python
            "questions": [{"text": text, "own_pick": pick, "header": QUESTION_HEADER, "multi": False, "options": options}],
```

with:

```python
            **decisions.asked("pipeline", text, options, own_pick=pick),
```

5. In `applied`, replace:

```python
    return {"choice": "Fix it" if asking["header"] == ROOT_HEADER else "Retry", "note": value, "reason": reason}
```

with:

```python
    return {"choice": "Fix it" if asking["ask"] == "root-cause" else "Retry", "note": value, "reason": reason}
```

6. Replace:

```python
def holds(run, state, header, klass):
```

with:

```python
def holds(run, state, ask, klass):
```

and, in `holds`, replace:

```python
    if not orchestrator.may_ask(orchestrator.mode(run), header, klass):
```

with:

```python
    if not orchestrator.may_ask(orchestrator.mode(run), ask, klass):
```

7. In `orchestrated`, replace:

```python
    state.update(asked=n, asking={"n": n, "request": req["id"], "header": first["header"], "class": klass,
```

with:

```python
    state.update(asked=n, asking={"n": n, "request": req["id"], "ask": decisions.ask_of(req), "class": klass,
```

(`first` stays: `ask_orchestrator(run, state, first)` writes its question file with the header words.)

8. In `hand_up`, replace:

```python
    log_answer(run, state.get("asking") or {"header": first.get("header")}, ans, applied=False, handed_up=why)
```

with:

```python
    log_answer(run, state.get("asking") or {"ask": decisions.ask_of(req)}, ans, applied=False, handed_up=why)
```

9. In `log_answer`, replace:

```python
    line = {"at": int(time.time()), "n": asking.get("n"), "question": asking.get("header"),
```

with:

```python
    line = {"at": int(time.time()), "n": asking.get("n"), "question": decisions.HEADERS.get(asking.get("ask")),
```

(The line keeps the words: `close_orchestrator` prints them in the pull request comment, for a person.)

10. In `await_orchestrator`, replace:

```python
    elif not orchestrator.may(orchestrator.mode(run), asking["header"], asking["class"], ans["choice"]):
```

with:

```python
    elif not orchestrator.may(orchestrator.mode(run), asking["ask"], asking["class"], ans["choice"]):
```

11. In `apply_answer`, replace:

```python
    if note and ((asking["header"] == QUESTION_HEADER and value == "Retry" and kind(note) == "note")
                 or (asking["header"] == ROOT_HEADER and value == "Fix it" and root_kind(note) == "note")):
```

with:

```python
    if note and ((asking["ask"] == "pipeline" and value == "Retry" and kind(note) == "note")
                 or (asking["ask"] == "root-cause" and value == "Fix it" and root_kind(note) == "note")):
```

12. In `build_step`, replace:

```python
        state.update(asked=n, asking={"n": n, "request": None, "header": BUILD_HEADER, "class": None,
```

with:

```python
        state.update(asked=n, asking={"n": n, "request": None, "ask": "build", "class": None,
```

and replace:

```python
        got, why = ask_orchestrator(run, state, {"header": BUILD_HEADER, "text": text, "options": BUILD_OPTIONS})
```

with:

```python
        got, why = ask_orchestrator(run, state, {"header": decisions.HEADERS["build"], "text": text,
                                                 "options": BUILD_OPTIONS})
```

13. Replace:

```python
    if not orchestrator.may(orchestrator.mode(run), BUILD_HEADER, None, ans["choice"]):
```

with:

```python
    if not orchestrator.may(orchestrator.mode(run), "build", None, ans["choice"]):
```

14. In `build_merge`, replace:

```python
            "questions": [{"text": f"The run's orchestrator chose to merge {pr}: {ans['reason']}", "header": BUILD_HEADER,
                           "multi": False, "options": [{"label": "Merge", "description": ""}]}],
```

with:

```python
            **decisions.asked("build", f"The run's orchestrator chose to merge {pr}: {ans['reason']}",
                              [{"label": "Merge", "description": ""}]),
```

15. In `send_back`, replace:

```python
        questions=[{"text": f"The run's orchestrator sent {state['pr']} back: {ans['reason']}", "header": BUILD_HEADER,
                    "multi": False, "options": [{"label": "Send back", "description": ""}]}],
```

with:

```python
        **decisions.asked("build", f"The run's orchestrator sent {state['pr']} back: {ans['reason']}",
                          [{"label": "Send back", "description": ""}]),
```

16. In `build_done`, replace:

```python
        log_answer(run, state.get("asking") or {"header": BUILD_HEADER}, ans,
```

with:

```python
        log_answer(run, state.get("asking") or {"ask": "build"}, ans,
```

Then `grep -nE "(QUESTION|ROOT|BUILD)_HEADER" engine/muster/pipeline.py` prints nothing.

In `muster/adhoc.py`, delete the line `BLOCKED_HEADER = "Blocked"`. In `blocked_request`, replace:

```python
            "questions": [{"text": text, "header": BLOCKED_HEADER, "multi": False, "options": options}],
```

with:

```python
            **decisions.asked("blocked", text, options),
```

In `blocked_questions`, replace:

```python
            and r["questions"][0].get("header") == BLOCKED_HEADER]
```

with:

```python
            and decisions.ask_of(r) == "blocked"]
```

In `answer_blocked`, the retry copy must keep the ask, or `blocked_questions` no longer finds it. Replace:

```python
            copy = {k: req[k] for k in ("held", "wait", "run", "choices")}
```

with:

```python
            copy = {k: req[k] for k in ("held", "wait", "run", "choices", "ask") if k in req}
```

In `muster/track.py`, in `ask_merge`, replace:

```python
        questions=[{"text": f"{name} is ready. Merge it?", "header": "Build", "multi": False,
                    "options": [{"label": label, "description": ""}]}])
```

with:

```python
        **decisions.asked("build", f"{name} is ready. Merge it?", [{"label": label, "description": ""}]))
```

In `muster/progress.py`, in `needs`, replace:

```python
    out = {}
    for r in reqs:
```

with:

```python
    from . import decisions  # lazy: decisions imports progress

    out = {}
    for r in reqs:
```

and replace:

```python
            word = {"Release": "release", "Root cause": "root cause", "Not live": "not live"}.get(
                r["questions"][0].get("header"), "question") if r.get("held") else "question"
```

with:

```python
            word = ("root cause" if decisions.ask_of(r) == "root-cause" else
                    {"release": "release", "waiting": "release", "not-live": "not live"}.get(
                        (r.get("release") or {}).get("ask"), "question")) if r.get("held") else "question"
```

These are the same words as before for every request muster makes: a root-cause question (also one about a release that is not live, whose `release.ask` is `not-live`) says "root cause"; a Release request (`release.ask` `release` or `waiting`, header "Release") says "release"; a Not live request (`release.ask` `not-live`, header "Not live") says "not live".

**Verify:** `bash scripts/test-engine.sh tests/test_decisions.py tests/test_orchestrator.py tests/test_progress.py tests/test_pipeline_loop.py tests/test_orchestrator_answer.py tests/test_orchestrator_hold.py tests/test_orchestrator_root.py tests/test_orchestrator_build.py tests/test_pipeline_bug.py tests/test_blocked_request.py tests/test_blocked_revision.py tests/test_track_merge.py tests/test_status.py tests/test_contract.py tests/test_state_walk.py`

## Task 4

**`handed_up`: why the run's orchestrator handed a question to the human**

**Exists because:** after a crash cuts a hand-up, `pipeline.answer` learns the reason by reading the first line of the question's text (`orchestrator.why_of`), so new words above a question lose the reason.

**Model:** sonnet

**Files:** `muster/decisions.py`, `muster/pipeline.py`, `muster/orchestrator.py`; test `tests/test_orchestrator_answer.py`.

**Interfaces:** it uses `decisions.ask_of(req)` (Task 3) and `orchestrator.lines(why, answer=None, body=None, own=None)` (exists). It gives, in `muster/decisions.py`:
- `hand_up(req, why, ans)`: one `update` of the request that sets `holder=None`, saves `handed_up=why`, and puts `orchestrator.lines(why, ans, first["text"], first.get("own_pick"))` above its first question. Returns the request as saved.
- `handed_up(req)`: `req.get("handed_up")`.
`orchestrator.why_of` is deleted. `orchestrator.HANDED_UP` and `orchestrator.lines` stay.

### Step 1: the failing tests

In `tests/test_orchestrator_answer.py`, replace:

```python
    assert "which this run leaves to you" in handed_up(auto, req)
```

with:

```python
    assert "which this run leaves to you" in handed_up(auto, req)
    assert decisions.handed_up(decisions.load(req["id"])) == "it chose Skip, which this run leaves to you (started at mode auto)"
```

and replace the whole test:

```python
def test_the_reason_of_a_hand_up_is_read_back_from_its_text():
    for answer_ in ({}, {"lean": "Skip", "looked": "the diff"}):
        assert orchestrator.why_of(orchestrator.lines("it broke: x", answer_, "the question")) == "it broke: x"
    assert orchestrator.why_of("the question") is None
```

with:

```python
def test_a_hand_up_cut_before_its_log_line_logs_the_reason_it_saved(auto, monkeypatch):
    req = stopped(auto)
    answers(auto, 1, choice="ask", reason="it needs a login", lean="Skip")
    with monkeypatch.context() as m:
        m.setattr(pipeline, "log_answer", dies)
        with pytest.raises(Died):
            advance(auto)
    saved = decisions.load(req["id"])
    first = saved["questions"][0]
    decisions.update(req["id"], questions=[{**first, "text": "the question, with no line above it"}])
    advance(auto)
    answer(auto, "Stop the pipeline")
    advance(auto)
    [line] = logged(auto)
    assert line["handed_up"] == decisions.handed_up(saved) == "it handed this to you, saying: it needs a login"
    assert not hasattr(orchestrator, "why_of")  # the reason is the field: the text is not read
```

`orchestrator`, `pipeline`, `answers`, `answer`, `dies`, `Died`, `stopped`, `advance` and `logged` are imported at the top of that file already.

Run the Verify command: both tests fail (`decisions.handed_up` does not exist).

### Step 2: the implementation

In `muster/decisions.py`, change the import line:

```python
from . import config, core, events, launcher, multiplexers, progress, sendback, states
```

to:

```python
from . import config, core, events, launcher, multiplexers, orchestrator, progress, sendback, states
```

(`orchestrator` imports nothing of muster, so there is no import loop.) After the function `ask_of` (Task 3), add:

```python
def hand_up(req, why, ans):
    """The held question is the human's: its handed_up (why the run's orchestrator did not settle it), the lines made
    from it above the question (orchestrator.lines), and the hold lifted, in one write. The request as saved."""
    first, *rest = req["questions"]
    text = orchestrator.lines(why, ans, first["text"], first.get("own_pick"))
    return update(req["id"], holder=None, handed_up=why, questions=[{**first, "text": text}, *rest])


def handed_up(req):
    """Why the run's orchestrator handed the request to the human (hand_up), or None."""
    return req.get("handed_up")
```

In `muster/pipeline.py`, replace the function:

```python
def hand_up(run, state, req, why, ans):
    """The question is the human's: the orchestrator's lines (orchestrator.lines) go above it and the hold is lifted,
    in one write. answer() finishes the rest when a crash cuts it here. The caller pages."""
    first, *rest = req["questions"]
    decisions.update(req["id"], holder=None,
                     questions=[{**first, "text": orchestrator.lines(why, ans, first["text"], first.get("own_pick"))}, *rest])
    log_answer(run, state.get("asking") or {"ask": decisions.ask_of(req)}, ans, applied=False, handed_up=why)
    state["asking"] = None
    save(run["card"], state)
```

with:

```python
def hand_up(run, state, req, why, ans):
    """The question is the human's: decisions.hand_up saves why, puts the orchestrator's lines above it and lifts the
    hold, in one write. answer() finishes the rest when a crash cuts it here. The caller pages."""
    decisions.hand_up(req, why, ans)
    log_answer(run, state.get("asking") or {"ask": decisions.ask_of(req)}, ans, applied=False, handed_up=why)
    state["asking"] = None
    save(run["card"], state)
```

In `answer`, replace:

```python
                   handed_up=orchestrator.why_of(req["questions"][0]["text"]) or "it did not answer")
```

with:

```python
                   handed_up=decisions.handed_up(req) or "it did not answer")
```

In `muster/orchestrator.py`, delete the function:

```python
def why_of(text):
    """The why that lines() put at the top of a question's text, or None when it has none."""
    first = text.split("\n", 1)[0]
    return first[len(HANDED_UP):] if first.startswith(HANDED_UP) else None
```

with the two blank lines after it. `pipeline.py` still uses `orchestrator` (`lines`, `may`, `mode`), so its import stays.

**Verify:** `bash scripts/test-engine.sh tests/test_orchestrator_answer.py tests/test_orchestrator_hold.py tests/test_orchestrator_root.py tests/test_orchestrator_build.py tests/test_decisions.py`

## Task 5

**`verdict` and `failed` of a checks reading, and `advised_by` of a build request**

**Exists because:** `release.failed_check` learns "a check failed" from a sentence, the merge of a Full access run and `progress.checks_tail` compare that sentence with "passed" and "running", and `decisions.advised` finds who recommended with a pattern over the request's text; any change of those words changes what muster does.

**Model:** sonnet

**Files:** `muster/release.py`, `muster/decisions.py`, `muster/progress.py`; tests `tests/test_decisions.py`, `tests/test_release.py`, `tests/test_progress.py`, `tests/test_review_end.py`, `tests/test_status.py`.

**Interfaces:** it uses `decisions.asked(...)` and the copy list of `decisions.fresh_request` as Task 3 left them. It gives:
- `release.rollup(pr)`: `(waiting, failed)`, the names of the checks that still run and of those that did not pass. `release.checks(pr)` uses it and is unchanged for its callers. `release.failed_check` is deleted.
- `decisions.reading(req, pr, now=None)` saves `verdict` (`green`, `wait` or `no`) and `failed` (the name of the first check that did not pass, or `None`) beside `head`, `result`, `at` and `tried` in `runs/<id>/checks.json`.
- `decisions.verdict_of(req)`: `(verdict, failed)` of the saved reading of the request's own head, or `(None, None)`.
- `decisions.checks_of(req)` still returns only `{head, result, at}`: what `muster status --json` prints under `checks` does not change.
- `decisions.lead(choice, by)`: the recommendation's line, `LEADS[choice].format(who=by)`. `recommend` saves `advised_by` (who recommended) on the build request. `decisions.advised_by(req)`: `req.get("advised_by")`.

### Step 1: the failing tests

In `tests/test_decisions.py`, add at the end:

```python
def test_a_reading_keeps_its_verdict_and_the_failed_check(world):
    req = decisions.create("build", "t_1", run=world.run_dict, pr=URL, head=HEAD)
    for rollup, verdict, failed in ((FAILED, "no", "engine"),
                                    ([{**FAILED[0], "conclusion": "SUCCESS"}], "green", None),
                                    ([{**FAILED[0], "status": "IN_PROGRESS", "conclusion": ""}], "wait", None)):
        decisions.reading(req, checks_view(rollup)(URL, ""))
        assert decisions.verdict_of(req) == (verdict, failed)
        assert set(decisions.checks_of(req)) == {"head", "result", "at"}  # what status prints stays as it was
    assert decisions.verdict_of({**req, "head": "b" * 40}) == (None, None)  # a reading of another head


def test_advised_swaps_the_lead_made_from_advised_by(world):
    text = "**🟡 PR #9 · T**\n**Ella recommends merging it.**\n\nWhy"
    req = decisions.create("build", "t_1", run=world.run_dict, pr=URL, head=HEAD, recommended="merge", advised_by="Ella",
                           questions=[{"text": text, "header": "Build", "multi": False, "options": []}])
    decisions.reading(req, checks_view(FAILED)(URL, ""))
    shown = decisions.advised(decisions.load(req["id"]))
    assert shown["recommended"] is None
    assert shown["questions"][0]["text"] == ("**🟡 PR #9 · T**\n**Don't merge it yet:** the check engine did not pass. "
                                             "Ella recommended merging it before that.\n\nWhy")
    other = decisions.update(req["id"], advised_by="Bob")  # the text names Ella: no pattern finds her
    assert decisions.advised(other)["questions"] == other["questions"]
    assert decisions.advised(other)["recommended"] is None
```

In `tests/test_release.py`, replace:

```python
    assert release.failed_check(got[1]) is (why is not ... and bool(why) and why.startswith("the check "))
```

with:

```python
    failed = release.rollup({"mergeStateStatus": state, "statusCheckRollup": rollup})[1]
    assert bool(failed) is (why is not ... and bool(why) and why.startswith("the check "))
    assert not hasattr(release, "failed_check")
```

In `tests/test_progress.py`, add this helper right before `test_recommended_says_a_check_that_did_not_pass`:

```python
def reading(monkeypatch, result, at):
    """decisions.checks_of and decisions.verdict_of for one saved reading of the head abc (result None: none)."""
    verdict = None if result is None else {"passed": "green", "running": "wait"}.get(result, "no")
    failed = "engine" if result == "the check engine did not pass" else None
    monkeypatch.setattr(decisions, "checks_of", lambda r: {"head": "abc", "result": result, "at": at} if result else None)
    monkeypatch.setattr(decisions, "verdict_of", lambda r: (verdict, failed))
```

Then, in the same file, replace:

```python
        monkeypatch.setattr(decisions, "checks_of", lambda r, result=result, at=at: (
            {"head": "abc", "result": result, "at": at} if result else None))
        k, text, _ = told(got)
```

with:

```python
        reading(monkeypatch, result, at)
        k, text, _ = told(got)
```

replace:

```python
        monkeypatch.setattr(decisions, "checks_of", lambda r, result=result, at=at: (
            {"head": "abc", "result": result, "at": at} if result else None))
        reading, got = progress.checks_tail(req, NOW)
        assert got == tail and reading == ({"head": "abc", "result": result, "at": at} if result else {})
```

with:

```python
        reading(monkeypatch, result, at)
        saved, got = progress.checks_tail(req, NOW)
        assert got == tail and saved == ({"head": "abc", "result": result, "at": at} if result else {})
```

replace:

```python
        monkeypatch.setattr(decisions, "checks_of", lambda r, result=result, at=at: {"head": "abc", "result": result, "at": at})
```

with:

```python
        reading(monkeypatch, result, at)
```

and replace:

```python
    monkeypatch.setattr(decisions, "checks_of", lambda r: {"head": "abc", "result": "passed", "at": NOW})
```

with:

```python
    reading(monkeypatch, "passed", NOW)
```

In `tests/test_review_end.py`, replace:

```python
    saved = decisions.load(rid)
    assert saved["recommended"] == "merge" and "**Coordinator recommends merging it.**" in saved["questions"][0]["text"]
```

with:

```python
    saved = decisions.load(rid)
    assert saved["recommended"] == "merge" and "**Coordinator recommends merging it.**" in saved["questions"][0]["text"]
    assert decisions.advised_by(saved) == "Coordinator"
```

replace:

```python
    for result in ("passed", "running"):
        core.save_json(decisions.checks_path(decisions.load(rid)), {**saved, "result": result})
```

with:

```python
    for result, verdict in (("passed", "green"), ("running", "wait")):
        core.save_json(decisions.checks_path(decisions.load(rid)),
                       {**saved, "result": result, "verdict": verdict, "failed": None})
```

and replace:

```python
    core.save_json(decisions.checks_path(req), {"head": "h1", "result": "the check ci did not pass", "at": time.time()})
```

with:

```python
    core.save_json(decisions.checks_path(req), {"head": "h1", "result": "the check ci did not pass", "verdict": "no",
                                                "failed": "ci", "at": time.time()})
```

In `tests/test_status.py`, in `test_a_reviewed_runs_why_carries_its_check_reading`, replace:

```python
    core.save_json(decisions.checks_path(req), {"head": "a" * 40, "result": "the check engine did not pass", "at": time.time()})
    run = one("t_c1")
```

with:

```python
    core.save_json(decisions.checks_path(req), {"head": "a" * 40, "result": "the check engine did not pass",
                                                "verdict": "no", "failed": "engine", "at": time.time()})
    run = one("t_c1")
```

replace:

```python
    core.save_json(decisions.checks_path(req), {"head": "a" * 40, "result": "running", "at": old})
```

with:

```python
    core.save_json(decisions.checks_path(req), {"head": "a" * 40, "result": "running", "verdict": "wait", "failed": None,
                                                "at": old})
```

and replace:

```python
    core.save_json(decisions.checks_path(req), {"head": "a" * 40, "result": "passed", "at": time.time()})
```

with:

```python
    core.save_json(decisions.checks_path(req), {"head": "a" * 40, "result": "passed", "verdict": "green", "failed": None,
                                                "at": time.time()})
```

Run the Verify command: the new tests fail, and so does the changed one in `test_release.py`.

### Step 2: the implementation

In `muster/release.py`, replace:

```python
def checks(pr):
    """("green", None), ("wait", why) or ("no", why) from one read of mergeStateStatus and statusCheckRollup. GitHub
    stays the authority on checks (decisions.MERGEABLE). An entry of a shape this does not know counts as failed."""
    waiting, failed = [], []
```

with:

```python
def rollup(pr):
    """(waiting, failed): the names of the checks that still run and of those that did not pass, from one read of
    statusCheckRollup. An entry of a shape this does not know counts as failed."""
    waiting, failed = [], []
```

then, at the end of the loop of that function, replace:

```python
            failed.append(name)
    state = pr.get("mergeStateStatus")
```

with:

```python
            failed.append(name)
    return waiting, failed


def checks(pr):
    """("green", None), ("wait", why) or ("no", why) from one read of mergeStateStatus and statusCheckRollup (rollup).
    GitHub stays the authority on checks (decisions.MERGEABLE)."""
    waiting, failed = rollup(pr)
    state = pr.get("mergeStateStatus")
```

and delete the function:

```python
def failed_check(result):
    """Whether a saved reading's result is the sentence checks() gives for a check that failed. False for its other "no",
    a merge state such as BEHIND or DIRTY: that holds the merge and says nothing against the work."""
    return bool(result) and result.startswith("the check ") and result.endswith(" did not pass")
```

with the two blank lines after it.

In `muster/decisions.py`, replace:

```python
def checks_of(req):
    """{head, result, at} for the request's own head, or None: what status prints and the words read."""
```

with:

```python
def checks_of(req):
    """{head, result, at} for the request's own head, or None: what status prints. Code reads verdict_of."""
```

After the function `checks_of`, add:

```python
def verdict_of(req):
    """(verdict, failed) of the saved reading of the request's own head (reading): verdict green, wait or no
    (release.checks), and failed the name of the check that did not pass, or None (a merge state such as BEHIND is no
    failed check). (None, None) with no reading of that head."""
    got = checks_file(req)
    if not req.get("head") or got.get("head") != req.get("head"):
        return None, None
    return got.get("verdict"), got.get("failed")
```

Replace the function `held_off`:

```python
def held_off(req):
    """The failed check that speaks against the request's saved advice to merge ("the check ci did not pass"), else None:
    other advice, no reading, checks that passed or still run, or only a merge state (release.failed_check)."""
    from . import release  # lazy: release imports decisions

    if req.get("kind") != "build" or req.get("recommended") != "merge":
        return None
    result = (checks_of(req) or {}).get("result")
    return result if release.failed_check(result) else None
```

with:

```python
def held_off(req):
    """The words of the failed check that speaks against the request's saved advice to merge ("the check ci did not
    pass"), else None: other advice, no reading, checks that passed or still run, or only a merge state (verdict_of
    gives no failed check)."""
    if req.get("kind") != "build" or req.get("recommended") != "merge" or verdict_of(req)[1] is None:
        return None
    return (checks_of(req) or {}).get("result")
```

Replace the function `advised` (its docstring names `recommended` in backticks; the text below is the rest of it, which must match):

```python
    why = held_off(req)
    if why is None:
        return req
    lead = re.compile(re.escape(f"**{LEADS['merge']}**").replace(re.escape("{who}"), "(.+?)"), re.MULTILINE)
    return {**req, "recommended": None, "questions": [
        {**q, "text": lead.sub(lambda m: f"**Don't merge it yet:** {why}. {m[1]} recommended merging it before that.",
                               q["text"], count=1)} for q in req.get("questions") or []]}
```

with:

```python
    why = held_off(req)
    if why is None:
        return req
    by = advised_by(req)
    old = f"**{lead('merge', by)}**" if by else None
    new = f"**Don't merge it yet:** {why}. {by} recommended merging it before that."
    return {**req, "recommended": None, "questions": [
        {**q, "text": q["text"].replace(old, new, 1) if old else q["text"]} for q in req.get("questions") or []]}


def lead(choice, by):
    """The line of a build request's text that says who recommends what (LEADS), made from advised_by."""
    return LEADS[choice].format(who=by)


def advised_by(req):
    """Who recommended the build request (recommend saves it), or None."""
    return req.get("advised_by")
```

and add this sentence at the end of the docstring of `advised`, before its closing quotes: `The line swapped is the exact one lead() made from advised_by; a request with no advised_by keeps its text.` (`re` stays imported: `NONE` and others use it.)

In `reading`, replace:

```python
    verdict, why = release.checks(pr)
    got = {"head": req["head"], "result": {"green": "passed", "wait": "running"}.get(verdict, why), "at": now, "tried": now}
```

with:

```python
    verdict, why = release.checks(pr)
    failed = release.rollup(pr)[1] if verdict == "no" else []
    got = {"head": req["head"], "result": {"green": "passed", "wait": "running"}.get(verdict, why), "verdict": verdict,
           "failed": failed[0] if failed else None, "at": now, "tried": now}
```

In `recommend`, replace:

```python
    text = card(f"🟡 {pr} · {short(run)}", LEADS[args.choice].format(who=who()), feedback, shown,
```

with:

```python
    by = who()
    text = card(f"🟡 {pr} · {short(run)}", lead(args.choice, by), feedback, shown,
```

and replace:

```python
                 choices=[[labels[a] for a in order]], recommended=args.choice,
```

with:

```python
                 choices=[[labels[a] for a in order]], recommended=args.choice, advised_by=by,
```

In `fresh_request`, replace:

```python
        "actions", "choices", "ask", "questions", "recommended", "hints", "release") if k in req}
```

with:

```python
        "actions", "choices", "ask", "questions", "recommended", "advised_by", "hints", "release") if k in req}
```

In `_merge` (the merge of a Full access run), replace:

```python
        got = reading(req, pr)
        result = got and got["result"]
        if result != "passed":
            stop("checks running" if result == "running" else result or "the checks were not read yet", refused=True)
            return
```

with:

```python
        got = reading(req, pr)
        verdict = verdict_of(req)[0] if got else None
        if verdict != "green":
            stop("checks running" if verdict == "wait" else got and got["result"] or "the checks were not read yet",
                 refused=True)
            return
```

In `muster/progress.py`, in `checks_tail`, replace:

```python
    c = (decisions.checks_of(req) if req else None) or {}
    if c.get("result") in (None, "passed"):
        return c, ""
    tail = " · checks running" if c["result"] == "running" else f" · {c['result']}"
```

with:

```python
    c = (decisions.checks_of(req) if req else None) or {}
    verdict = decisions.verdict_of(req)[0] if c else None
    if verdict in (None, "green"):
        return c, ""
    tail = " · checks running" if verdict == "wait" else f" · {c['result']}"
```

A reading saved before this change has no `verdict` until Task 6's step runs; until then it reads as no reading.

**Verify:** `bash scripts/test-engine.sh tests/test_decisions.py tests/test_release.py tests/test_progress.py tests/test_review_end.py tests/test_status.py tests/test_track_merge.py tests/test_github_walk.py tests/test_inbox.py tests/test_cards.py`

## Task 6

**The one-time step: old records get their fields, and `sendback.SENT` goes**

**Exists because:** without it, every request, checks reading and steps record saved before this pull request has none of the new fields, so a merged run reads as sent-back and a held question is lost the minute the engine is updated; a fall-back to the words in each reader would keep the word reading for ever (design, "Cut and why").

**Model:** opus

**Files:** `muster/decisions.py`, `muster/runs.py`, `muster/sendback.py`; new test `tests/test_carry_facts.py`.

**Interfaces:** it uses, from earlier tasks, `decisions.result_of(req)`, `decisions.ask_of(req)`, `decisions.handed_up(req)`, `decisions.verdict_of(req)`, `decisions.HEADERS` and `orchestrator.HANDED_UP` (`decisions.py` imports `orchestrator` since Task 4). It gives `decisions.carry_facts()`, its marker name `decisions.FACTS_CARRIED = "facts-carried"`, and its word tables `OLD_RESULTS`, `OLD_SENT`, `OLD_ASKS`, `OLD_FAILED`. `runs.flush` calls it once per flush, beside `carries.carry()`, before the loop over the runs.

Why a function in `decisions.py` and not a new file: it writes requests, which only `decisions.py` writes, and the keys `handed_up` and `verdict`, which the guard of Task 7 allows only there. It is the only code that reads the old words; issue #585 deletes it once the marker is on every machine that runs muster.

What it writes, and only into a record that lacks the key (a key that is there, also as `null`, is newer than the words: learnings 654 and 911):
- each request in `decisions/` and `decisions/archive/`: `result` (a done request whose outcome starts with `✅ Merged`, `Merged PR` or `⏳ Merge queued`, or is one of the three messages of a delivered send-back), `ask` (a held question, or a build request, whose header is `Root cause`, `Pipeline`, `Blocked` or `Build`), `handed_up` (a held question whose first line starts with `orchestrator.HANDED_UP`), `advised_by` (a build request that recommends `merge` and whose text holds the old lead line: the name in it);
- each `runs/<id>/checks.json` that has a `result`: `verdict` and `failed`;
- each `runs/<id>/run.json` whose `"pipeline_state"` has an `asking` with a `header` and no `ask`: `asking.ask`.

The marker is written only when every record that can be read was done. A record that cannot be read now (an `OSError`, or a run whose lock is busy) leaves no marker, and the next flush tries again (as `carries.carry`). A file that does not parse is logged and skipped, and it holds nothing: `core.save_json` writes whole or not at all, so such a file never gets better, `decisions.read_all` skips it too, and a marker that waits for it would make every flush read every record for ever.

### Step 1: the failing test

Create `tests/test_carry_facts.py`:

```python
"""decisions.carry_facts: once for a data dir, the facts that older records kept only in words become fields
(docs/decisions/2026-12-13-facts-in-fields.md). Each record is written here in its old shape, as an older muster saved it."""
import json

from muster import config, core, decisions, launcher, orchestrator, runs, sendback, states

WHY = "it chose Skip, which this run leaves to you"
SENT = (sendback.DELIVERED, "✓ Feedback delivered · revision pending", "Sent ✓")  # an outcome now, before #58, #48


def old(rid, **fields):
    """A request file as an older muster saved it: no result, ask or handed_up. An ended one is in archive/."""
    archived = fields.get("status") in decisions.TERMINAL
    path = decisions.root() / ("archive" if archived else "") / f"{rid}.json"
    core.save_json(path, {"id": rid, "run_card": "t_1", "audit": [], "created_at": 1, **fields})
    return path


def held(header, text="Retry?"):
    return {"kind": "question", "status": "open", "held": True,
            "questions": [{"text": text, "header": header, "multi": False, "options": []}]}


def build(status, outcome):
    return {"kind": "build", "status": status, "outcome": outcome,
            "questions": [{"text": "Merge?", "header": "Build", "multi": False, "options": []}]}


def run_with(run_id, asking=None, reading=None):
    """A run.json whose steps record has this asking, and its checks.json when reading is given."""
    directory = runs.run_dir(run_id)
    directory.mkdir(parents=True, exist_ok=True)
    core.save_json(directory / "run.json", {"role": "coder", "pipeline_state": {"step": "coder", "asking": asking}})
    if reading is not None:
        core.save_json(directory / "checks.json", reading)


def read(path):
    return json.loads(path.read_text())


def marker():
    return config.data_dir() / decisions.FACTS_CARRIED


def test_old_requests_get_result_ask_and_handed_up():
    want = {  # id: (the old request, the keys the step adds)
        "m1": (build("done", "✅ Merged by itself\nx"), {"result": "merged", "ask": "build"}),
        "m2": (build("done", "Merged PR #3"), {"result": "merged", "ask": "build"}),  # a Full access merge
        "m3": (build("done", "✅ Merged outside muster\nx"), {"result": "merged", "ask": "build"}),
        "q1": (build("done", "⏳ Merge queued\nx"), {"result": "queued", "ask": "build"}),
        "q2": (build("failed", "Merge queued, then GitHub did not merge it"), {"ask": "build"}),
        "l1": (build("done", "⏸ Left open\nx"), {"ask": "build"}),
        "s0": ({"kind": "feedback", "status": "done", "outcome": SENT[0]}, {"result": "delivered"}),
        "s1": ({"kind": "feedback", "status": "done", "outcome": SENT[1]}, {"result": "delivered"}),
        "s2": ({"kind": "feedback", "status": "done", "outcome": SENT[2]}, {"result": "delivered"}),
        "c1": (build("done", SENT[0]), {"result": "delivered", "ask": "build"}),  # a build request's copy
        "r1": (held("Root cause"), {"ask": "root-cause"}),
        "p1": (held("Pipeline", f"{orchestrator.HANDED_UP}{WHY}\nMy pick: Skip\n\nDetails\nRetry?"),
               {"ask": "pipeline", "handed_up": WHY}),
        "b1": (held("Blocked"), {"ask": "blocked"}),
        "a1": ({"kind": "question", "status": "open", "questions": [{"text": "?", "header": "Build"}]}, {}),  # an agent's
        "x1": ({**build("done", "✅ Merged\nx"), "result": None, "ask": None}, {}),  # a key that is there, null too, stays
        "v1": ({"kind": "build", "status": "open", "recommended": "merge", "questions": [
            {"text": f"🟡 PR #3\n**{decisions.lead('merge', 'Hermes')}**\nThe review.", "header": "Build"}]},
               {"ask": "build", "advised_by": "Hermes"}),
        "v2": ({"kind": "build", "status": "open", "recommended": "send-back", "questions": [
            {"text": f"**{decisions.lead('send-back', 'Hermes')}**", "header": "Build"}]}, {"ask": "build"}),  # no merge advice
    }
    paths = {rid: old(rid, **fields) for rid, (fields, _) in want.items()}
    before = {rid: read(path) for rid, path in paths.items()}
    decisions.carry_facts()
    for rid, (_, added) in want.items():
        assert decisions.load(rid) == {**before[rid], **added}, rid
    assert marker().exists()


def test_old_readings_and_steps_records_get_their_fields():
    readings = {  # run id: (the old checks.json, the keys the step adds)
        "t_1": ({"head": "h", "result": "the check ci did not pass", "at": 1}, {"verdict": "no", "failed": "ci"}),
        "t_2": ({"head": "h", "result": "passed", "at": 1}, {"verdict": "green", "failed": None}),
        "t_3": ({"head": "h", "result": "running", "at": 1}, {"verdict": "wait", "failed": None}),
        "t_4": ({"head": "h", "result": "GitHub's merge state is DIRTY", "at": 1}, {"verdict": "no", "failed": None}),
        "t_5": ({"head": "h", "tried": 1}, {}),  # only a failed try: no reading
        "t_6": ({"head": "h", "result": "passed", "verdict": "no", "failed": "ci", "at": 1}, {}),  # newer than its words
    }
    asks = {"t_1": ({"n": 1, "header": "Pipeline"}, "pipeline"), "t_2": ({"n": 1, "header": "Root cause"}, "root-cause"),
            "t_3": ({"n": 1, "header": "Build"}, "build"), "t_4": (None, None),
            "t_5": ({"n": 1, "header": "Build", "ask": "pipeline"}, "pipeline"), "t_6": ({"n": 1}, None)}
    for run_id, (reading, _) in readings.items():
        run_with(run_id, asks[run_id][0], reading)
    decisions.carry_facts()
    for run_id, (reading, added) in readings.items():
        assert read(runs.run_dir(run_id) / "checks.json") == {**reading, **added}, run_id
    for run_id, (asking, ask) in asks.items():
        want = asking if asking is None or ask is None else {**asking, "ask": ask}
        assert runs.load(run_id)["pipeline_state"]["asking"] == want, run_id
    assert marker().exists()


def test_a_file_that_does_not_parse_is_skipped_and_holds_nothing():
    old("m1", **build("done", "✅ Merged\nx"))
    bad = decisions.root() / "bad.json"
    bad.write_text("{oops")
    run_with("t_1", {"n": 1, "header": "Pipeline"})
    (runs.run_dir("t_1") / "checks.json").write_text("[1, 2")
    decisions.carry_facts()
    assert decisions.result_of(decisions.load("m1")) == "merged" and bad.read_text() == "{oops"
    assert runs.load("t_1")["pipeline_state"]["asking"]["ask"] == "pipeline"  # the bad checks.json did not stop its run
    assert marker().exists() and "carry_facts: bad.json" in core.log_path("decisions").read_text()


def test_a_request_that_cannot_be_read_now_leaves_no_marker(monkeypatch):
    old("m1", **build("done", "✅ Merged\nx"))
    real = decisions.load

    def unread(rid):
        raise OSError("the disk did not answer")

    monkeypatch.setattr(decisions, "load", unread)
    decisions.carry_facts()
    assert not marker().exists()
    monkeypatch.setattr(decisions, "load", real)
    decisions.carry_facts()
    assert decisions.result_of(decisions.load("m1")) == "merged" and marker().exists()


def test_a_busy_run_leaves_no_marker(monkeypatch):
    run_with("t_1", {"n": 1, "header": "Pipeline"})

    def busy(run_id, wait=0):
        raise launcher.LaunchFailure("busy", "the run's lock is held")

    monkeypatch.setattr(states, "lock", busy)
    decisions.carry_facts()
    assert "ask" not in runs.load("t_1")["pipeline_state"]["asking"] and not marker().exists()


def test_a_second_run_changes_nothing_and_the_marker_ends_it():
    path = old("m1", **build("done", "✅ Merged\nx"))
    run_with("t_1", {"n": 1, "header": "Pipeline"}, {"head": "h", "result": "passed", "at": 1})
    files = [path, runs.run_dir("t_1") / "run.json", runs.run_dir("t_1") / "checks.json"]
    decisions.carry_facts()
    first = [f.read_bytes() for f in files]
    marker().unlink()
    decisions.carry_facts()  # with no marker it runs again, and every key is there: it writes nothing
    assert [f.read_bytes() for f in files] == first and marker().exists()
    later = old("m2", **build("done", "✅ Merged\nx"))
    decisions.carry_facts()
    assert "result" not in read(later)  # the marker is there: nothing is read again


def test_the_flush_runs_it_and_its_failure_never_stops_the_flush(monkeypatch):
    calls = []

    def fails():
        calls.append(1)
        raise OSError("disk full")

    monkeypatch.setattr(decisions, "carry_facts", fails)
    runs.flush()
    assert calls == [1] and "carry of the facts kept in words: disk full" in runs.log_path().read_text()
```

Run the Verify command: every test fails (`AttributeError: ... carry_facts`).

### Step 2: the implementation

In `muster/decisions.py`, add this block after the function `advised_by` (Task 5):

```python
# -- the one-time step: facts that older records kept only in words become fields (issue #585 deletes it) ---------

FACTS_CARRIED = "facts-carried"  # <data dir>/facts-carried: carry_facts() ran on every record
OLD_RESULTS = (("✅ Merged", "merged"), ("Merged PR", "merged"), ("⏳ Merge queued", "queued"))  # an outcome's first words
OLD_SENT = (DELIVERED, "✓ Feedback delivered · revision pending", "Sent ✓")  # delivered: now, before #58, before #48
OLD_ASKS = {"Root cause": "root-cause", "Pipeline": "pipeline", "Blocked": "blocked", "Build": "build"}  # header: ask
OLD_FAILED = ("the check ", " did not pass")  # release.checks' words for a check that failed


def carry_facts():
    """Once for a data dir: each fact that older records kept only in words is written as its field, so no reader looks
    at the words (docs/decisions/2026-12-13-facts-in-fields.md). This and old_request and old_reading are the only code
    that reads those words; issue #585 deletes them once the marker is on every machine that runs muster.

    A key is written only into a record that lacks it: a key that is there, also as null, is newer than the words.
    Requests (decisions/ and decisions/archive/): result, ask, handed_up and advised_by (old_request). Each run's checks.json:
    verdict and failed (old_reading). Each run's steps record (run.json "pipeline_state"): asking.ask from
    asking.header. The marker is written only when every record that can be read was done: an OSError, or a run whose
    lock is busy, leaves none, and the next flush tries again. A file that does not parse is logged and skipped and
    holds nothing: save_json writes whole or not at all, so it never gets better, and read_all skips it too."""
    from . import runs  # lazy: runs imports events, which imports this module

    marker = config.data_dir() / FACTS_CARRIED
    if marker.exists():
        return
    done = True
    for path in [*sorted(root().glob("*.json")), *sorted((root() / "archive").glob("*.json"))]:
        try:
            with locked(path.stem):
                req = load(path.stem)
                more = old_request(req)
                if more:
                    save({**req, **more})
        except (ValueError, TypeError, AttributeError) as caught:  # it does not parse, or is no request: skipped for good
            core.log("decisions", f"carry_facts: {path.name}: {caught}")
        except OSError as caught:
            core.log("decisions", f"carry_facts: {path.name}: {caught}")
            done = False
    folders = sorted(p for p in runs.runs_dir().iterdir() if p.is_dir()) if runs.runs_dir().is_dir() else []
    for folder in folders:
        try:
            reading_path = folder / "checks.json"
            if reading_path.is_file():
                try:
                    got = json.loads(reading_path.read_text())
                    more = old_reading(got)
                except (ValueError, TypeError, AttributeError) as caught:  # it does not parse: skipped for good
                    core.log("decisions", f"carry_facts: {folder.name}/checks.json: {caught}")
                    more = None
                if more:  # no lock, as reading() takes none: a reading saved meanwhile is read again in CHECKS_OLD
                    core.save_json(reading_path, {**got, **more})
            if (folder / "run.json").is_file():
                with states.lock(folder.name):
                    steps = runs.load(folder.name).get("pipeline_state")
                    asking = steps.get("asking") if isinstance(steps, dict) else None
                    ask = OLD_ASKS.get(asking.get("header")) if isinstance(asking, dict) and "ask" not in asking else None
                    if ask:
                        runs.save_steps(folder.name, {**steps, "asking": {**asking, "ask": ask}})
        except (ValueError, TypeError, AttributeError) as caught:  # a run.json that does not parse: skipped for good
            core.log("decisions", f"carry_facts: {folder.name}: {caught}")
        except (OSError, launcher.LaunchFailure) as caught:
            core.log("decisions", f"carry_facts: {folder.name}: {caught}")
            done = False
    if done:
        marker.write_text("")


def old_request(req):
    """The fields an older request kept only in words, for each key it lacks (carry_facts): result from an outcome's
    first words, ask from a question's header, handed_up from the first line the run's orchestrator put above it, and
    advised_by from the lead line of a build request that recommends a merge."""
    out, outcome = {}, req.get("outcome") or ""
    first = (req.get("questions") or [{}])[0]
    if "result" not in req and req.get("status") == "done":
        got = "delivered" if outcome in OLD_SENT else next((r for words, r in OLD_RESULTS if outcome.startswith(words)), None)
        if got:
            out["result"] = got
    if "ask" not in req and (req.get("held") or req.get("kind") == "build") and first.get("header") in OLD_ASKS:
        out["ask"] = OLD_ASKS[first["header"]]
    line = (first.get("text") or "").split("\n", 1)[0]
    if "handed_up" not in req and req.get("held") and line.startswith(orchestrator.HANDED_UP):
        out["handed_up"] = line[len(orchestrator.HANDED_UP):]
    if "advised_by" not in req and req.get("kind") == "build" and req.get("recommended") == "merge":
        found = re.search(re.escape(f"**{LEADS['merge']}**").replace(re.escape("{who}"), "(.+?)"), first.get("text") or "")
        if found:  # the pattern advised() ran over this text before advised_by was saved
            out["advised_by"] = found[1]
    return out


def old_reading(got):
    """verdict and failed of an older checks reading, from the words of its result, for each key it lacks (carry_facts).
    A file with no result (only a failed try) gets none."""
    result, out = got.get("result"), {}
    if not isinstance(result, str):
        return out
    if "verdict" not in got:
        out["verdict"] = {"passed": "green", "running": "wait"}.get(result, "no")
    if "failed" not in got:
        named = result.startswith(OLD_FAILED[0]) and result.endswith(OLD_FAILED[1])
        out["failed"] = result[len(OLD_FAILED[0]):-len(OLD_FAILED[1])] if named else None
    return out
```

In `muster/runs.py`, in `flush`, replace:

```python
    from . import adhoc, carries, conflicts, pipeline, states, track  # lazy: they import runs at the top of the module
```

with:

```python
    from . import (  # lazy: they import runs at the top of the module
        adhoc,
        carries,
        conflicts,
        decisions,
        pipeline,
        states,
        track,
    )
```

and replace:

```python
        except Exception as error:  # noqa: BLE001 - the carry never stops a flush
            log(f"carry of the old cards: {error}")
```

with:

```python
        except Exception as error:  # noqa: BLE001 - the carry never stops a flush
            log(f"carry of the old cards: {error}")
        try:  # once, before the loop: the facts that older records kept only in words become fields
            decisions.carry_facts()
        except Exception as error:  # noqa: BLE001 - the carry never stops a flush
            log(f"carry of the facts kept in words: {error}")
```

In `muster/sendback.py`, delete the line:

```python
SENT = (DELIVERED, "✓ Feedback delivered · revision pending", "Sent ✓")  # its outcome now, before #58, before #48
```

Its three messages are `decisions.OLD_SENT` now. `grep -rn "sendback.SENT\|SENT = (DELIVERED" engine` then prints only the `OLD_SENT` line.

### Step 3: the proof on this machine's records (learning 944)

Run this once, by hand, on the machine that runs muster, outside any sandbox (it reads `~/.muster/data`, or `$MUSTER_HOME/data`, and writes only a scratch folder). It copies the requests, and each run's `run.json` and `checks.json` by name (`runs/` also holds gigabytes of work files), runs the step on the copy with every outside command refused (`PATH=/nonexistent`), and compares each record before and after.

```bash
cd engine
SRC="${MUSTER_HOME:-$HOME/.muster}/data"
SCRATCH=$(mktemp -d "${TMPDIR:-/tmp}/facts-proof.XXXXXX")
mkdir -p "$SCRATCH/home/data/runs"
cp -R "$SRC/decisions" "$SCRATCH/home/data/decisions"
for dir in "$SRC"/runs/*/; do
  id=$(basename "$dir")
  mkdir -p "$SCRATCH/home/data/runs/$id"
  for name in run.json checks.json; do
    if [ -f "$dir$name" ]; then cp "$dir$name" "$SCRATCH/home/data/runs/$id/$name"; fi
  done
done
cat > "$SCRATCH/compare.py" <<'EOF'
"""carry_facts on a copy of real records: each record before and after, then a second run that must change nothing."""
import json

from muster import config, decisions, sendback, states

data = config.data_dir()


def snapshot():
    files = [*data.glob("decisions/*.json"), *data.glob("decisions/archive/*.json"), *data.glob("runs/*/checks.json"),
             *data.glob("runs/*/run.json")]
    return {p.relative_to(data).as_posix(): p.read_bytes() for p in files}


def words(req):
    """What the removed word reading made of a done build request."""
    outcome = req.get("outcome") or ""
    return "merged" if outcome.startswith("✅ Merged") else "queued" if outcome.startswith("⏳ Merge queued") else "other"


before = snapshot()
decisions.carry_facts()
after = snapshot()
counts, odd = {}, []
for name, raw in before.items():
    try:
        old, new = json.loads(raw), json.loads(after[name])
    except ValueError:
        odd.append(f"{name}: does not parse")
        continue
    if not isinstance(old, dict):
        continue
    added = {k: new[k] for k in new if k not in old}
    changed = [k for k in old if new.get(k) != old[k] and not (name.endswith("run.json") and k == "pipeline_state")]
    if changed:
        odd.append(f"{name}: changed {changed}")
    for k, v in added.items():
        counts[f"{name.split('/')[0]} {k}={v}"] = counts.get(f"{name.split('/')[0]} {k}={v}", 0) + 1
    if name.startswith("decisions/"):
        if set(added) - {"result", "ask", "handed_up", "advised_by"}:
            odd.append(f"{name}: added {sorted(added)}")
        if new.get("kind") == "build" and new.get("status") == "done":
            fact, said = states.build_fact(None, [new]), words(old)
            if (said != "other" and fact != said) or (said == "other" and fact in ("merged", "queued")):
                odd.append(f"{name}: the words read {said}, the field reads {fact}: {(old.get('outcome') or '')[:40]!r}")
        if new.get("kind") == "feedback" and sendback.arrived(new) != (
                old.get("status") == "done" and old.get("outcome") in decisions.OLD_SENT):
            odd.append(f"{name}: delivered differs")
        ask = decisions.ask_of(new)
        if ask and decisions.HEADERS[ask] != new["questions"][0]["header"]:
            odd.append(f"{name}: ask {ask} for the header {new['questions'][0]['header']}")
    if name.endswith("checks.json") and isinstance(old.get("result"), str):
        want = {"passed": "green", "running": "wait"}.get(old["result"], "no")
        if new.get("verdict") != want:
            odd.append(f"{name}: verdict {new.get('verdict')} for {old['result']!r}")
    if name.endswith("run.json"):
        was = old.get("pipeline_state") if isinstance(old.get("pipeline_state"), dict) else {}
        now = new.get("pipeline_state") if isinstance(new.get("pipeline_state"), dict) else {}
        if {k: v for k, v in now.items() if k != "asking"} != {k: v for k, v in was.items() if k != "asking"}:
            odd.append(f"{name}: the steps record changed beyond asking")
print(json.dumps(counts, indent=1, sort_keys=True))
print("\n".join(odd) or "no difference but the new fields")
print("marker:", (data / decisions.FACTS_CARRIED).exists())
(data / decisions.FACTS_CARRIED).unlink(missing_ok=True)
decisions.carry_facts()
print("the second run changed:", [n for n, raw in snapshot().items() if after.get(n) != raw] or "nothing")
EOF
env -i HOME="$SCRATCH" PATH=/nonexistent MUSTER_HOME="$SCRATCH/home" PYTHONPATH="$PWD" "$PWD/.venv/bin/python" "$SCRATCH/compare.py"
```

What it must print: counts of the added keys; "marker: True"; "the second run changed: nothing"; and no difference but one kind: build requests whose outcome starts with `Merged PR` (Full access merges), where the words read `other` and the field reads `merged`. That is the fix of the `Merged PR #3` fault; nothing reads it for a Full access run yet (#453). Any other line is a fault: stop and report it. Put the printed counts and lines in the pull request body. Then `rm -rf "$SCRATCH"`.

`tests/test_carry_facts.py` is a new file.

**Verify:** `bash scripts/test-engine.sh tests/test_carry_facts.py tests/test_sendback.py tests/test_runs.py tests/test_carry_cards.py`

## Task 7

**The check of the rule: the walk with other words, and the guard of the keys**

**Exists because:** without them a later change can read a fact from words again, or name a raw key outside `decisions.py`, and nothing fails.

**Model:** opus

**Files:** `muster/release.py`; new tests `tests/test_state_walk_words.py` and `tests/test_facts_owned.py`.

**Interfaces:** it uses every name the earlier tasks gave: in `muster/decisions.py` `QUEUED`, `DELIVERED`, `MERGED_OUTSIDE`, `merged(req, kind, text, head)`, `LEADS`, `HEADERS`, `ended_as`, `asked`; `sendback.DELIVERED`; `adhoc.SENT` and `adhoc.STOPPED`; `release.HEADER` and `release.NOT_LIVE`; `orchestrator.HANDED_UP`. These are all the words of an outcome, a header or a hand-up line that the engine writes for a person on a request, and the walk replaces each of them.

`release.question` takes `header=HEADER` as a default argument, which Python binds once, at import: a test that changes `release.HEADER` would not change it. So this task makes the default `None` and reads `HEADER` at the call.

### Step 1: the failing tests

Create `tests/test_state_walk_words.py`:

```python
"""The state walk again, with other words: each outcome, header and hand-up line that muster writes for a person on a
request is replaced, and every walk must still end where the table says. So no move learns a fact from those words
(docs/decisions/2026-12-13-facts-in-fields.md, the check of the rule). The walks are test_state_walk's own, collected
here a second time; the fixture below changes the words for each of them. A walk that fails only here reads a fact
from words: fix that reader, never this file."""
import pytest

import muster.adhoc as adhoc
import muster.decisions as decisions
import muster.orchestrator as orchestrator
import muster.release as release
import muster.sendback as sendback
from tests.test_state_walk import *  # noqa: F403 - every walk and its fixtures, run again with other words

OTHER = "Other words"


@pytest.fixture(autouse=True)
def other_words(monkeypatch):
    """Each word a person reads in place of a fact: the outcomes, the headers, the leads and the hand-up line."""
    for module, name in ((decisions, "QUEUED"), (decisions, "DELIVERED"), (sendback, "DELIVERED"), (adhoc, "SENT"),
                         (adhoc, "STOPPED"), (release, "HEADER"), (release, "NOT_LIVE")):
        monkeypatch.setattr(module, name, f"{OTHER}: {module.__name__}.{name}")
    monkeypatch.setattr(decisions, "MERGED_OUTSIDE", OTHER + ": merged outside muster, {url}")
    monkeypatch.setattr(decisions, "merged", lambda req, kind, text, head: f"{OTHER}: merged at {head}")
    monkeypatch.setattr(decisions, "LEADS", {k: OTHER + ": {who} on " + k + "." for k in decisions.LEADS})
    monkeypatch.setattr(decisions, "HEADERS", {k: f"{OTHER}: {k}" for k in decisions.HEADERS})
    monkeypatch.setattr(orchestrator, "HANDED_UP", f"{OTHER}, handed up: ")


def test_the_words_are_other_words():
    assert decisions.ended_as("queued")["outcome"].startswith(OTHER)
    assert decisions.ended_as("delivered")["outcome"].startswith(OTHER)
    assert decisions.asked("pipeline", "?", [])["questions"][0]["header"].startswith(OTHER)
    assert orchestrator.lines("why").startswith(OTHER)
    assert release.question.__defaults__[0] is None  # the header is read at the call, so the new words reach it
```

Create `tests/test_facts_owned.py`:

```python
"""The module that owns a record owns its facts (docs/decisions/2026-12-13-facts-in-fields.md, item 2). A key whose name
is its own is named in quotes only in decisions.py, where one function saves it and one reads it. OTHER_RECORDS counts
the places where another record has a key of the same name, so a new use fails."""
import re
from pathlib import Path

import pytest

import muster

ROOT = Path(muster.__file__).parent
KEYS = ("handed_up", "advised_by", "verdict")
# pipeline.py: each orchestrator.jsonl line keeps "handed_up" (3), and the steps record and a finding keep "verdict"
# (9); release.py reads the steps record's "verdict" (1).
OTHER_RECORDS = {("pipeline.py", "handed_up"): 3, ("pipeline.py", "verdict"): 9, ("release.py", "verdict"): 1}


def pattern(key):
    return re.compile(rf"""["']{key}["']""")


def named(key):
    """{file under muster/: how often it names key in quotes}, for each file that names it."""
    found = {path.relative_to(ROOT).as_posix(): len(pattern(key).findall(path.read_text()))
             for path in sorted(ROOT.rglob("*.py"))}
    return {name: n for name, n in found.items() if n}


def test_the_pattern_sees_both_quotes_and_no_other_word():
    assert len(pattern("verdict").findall("""x["verdict"] or x.get('verdict') or verdict_of(x) or "verdicts" """)) == 2


@pytest.mark.parametrize("key", KEYS)
def test_only_decisions_names_the_key(key):
    got = named(key)
    assert "decisions.py" in got  # its owner saves and reads it
    assert {name: n for name, n in got.items() if name != "decisions.py"} == {
        name: n for (name, k), n in OTHER_RECORDS.items() if k == key}
```

Run the Verify command: `test_the_words_are_other_words` fails (the default of `release.question` is `HEADER`). If any walk of `tests/test_state_walk_words.py` fails, it is a reader of words that the earlier tasks missed: find it, make it read the field through the owning function, and say so in the pull request. Do not change the walk, and do not add a name to `other_words` to make a walk pass.

### Step 2: the implementation

In `muster/release.py`, replace:

```python
def question(repo, rec, change, ask, entries, text, options, choices, header=HEADER, branch=None, sha=None,
             refused=None):
```

with:

```python
def question(repo, rec, change, ask, entries, text, options, choices, header=None, branch=None, sha=None,
             refused=None):
```

and, in the same function, replace:

```python
        questions=[{"text": text, "header": header, "multi": False, "options": options}], choices=choices,
```

with:

```python
        questions=[{"text": text, "header": header or HEADER, "multi": False, "options": options}], choices=choices,
```

Both new test files are new.

**Verify:** `bash scripts/test-engine.sh tests/test_state_walk_words.py tests/test_facts_owned.py tests/test_state_walk.py tests/test_release.py`

## Task 8

**The manual says where the new facts are kept**

**Exists because:** `docs/muster/reference.md` lists what `runs/<card>/checks.json` holds, and `docs/muster/architecture.md` lists what each module does; both would be out of date.

**Model:** haiku

**Files:** `docs/muster/reference.md`, `docs/muster/architecture.md`.

**Interfaces:** none. The names it writes: `verdict`, `failed` (Task 5), `decisions.carry_facts` (Task 6).

### Step 1: the check

Run the Verify command first: it passes now and must still pass after the edit (in `docs/muster` the word for a request, outside backticks, is "request", never the retired word for it).

### Step 2: the edit

In `docs/muster/reference.md`, replace:

```markdown
The reading is kept in `runs/<card>/checks.json`, read by the sweep each minute or by `status` when none or an old one is saved.
```

with:

```markdown
The reading is kept in `runs/<card>/checks.json`, read by the sweep each minute or by `status` when none or an old one is saved. That file also keeps `verdict` (`green`, `wait` or `no`) and `failed` (the name of the check that did not pass, or null): the engine reads those, and `status` does not print them.
```

In `docs/muster/architecture.md`, replace:

```markdown
| `decisions` | The request store (one JSON file per question, approval or build), the actions a tap carries out, and the activation handoff after a merge |
```

with:

```markdown
| `decisions` | The request store (one JSON file per question, approval or build), the actions a tap carries out, and the activation handoff after a merge. It owns the facts of a request (`result`, `ask`, `handed_up`, `advised_by`) and of a checks reading (`verdict`, `failed`): one function saves each and one reads it. `carry_facts` runs once per data dir and writes those fields into older records from their words (issue #585 deletes it) |
```

**Verify:** `bash hooks/glossary.test.sh docs/muster`

## Not in this plan

- Pull request 2 of the design: problems and the pipeline record (a problem row's `key` and `what`, `note_by`, `choice`, a finding's `lens`, `again`).
- Pull request 3 of the design: reasons that functions return (a code beside the sentence in `decisions.refusal` and `decisions.rereview`; `decisions.closed` and `adhoc.py` read the code).
- Issue #453: the release of a Full access merge. This plan only saves `result: merged` for it (Task 1); nothing reads it.
- Issue #585: the deletion of `decisions.carry_facts` and its word tables, once the marker `facts-carried` is on every machine that runs muster.
- A command that runs after the update and before the first flush (at most one timer tick) reads an old record with no field. All of it heals at that flush but one thing: a `muster recommend` in that gap counts no delivered send-back, and saves that `cycle` on its new request. The design accepts this cost ("Cut and why"). The pull request body must say: after the pull, run `muster flush` once on each machine.
- `carry_facts` writes `checks.json` with no lock, as `reading()` does: a reading saved at the same moment can be lost, and is read again within `CHECKS_OLD`.
- `docs/learnings.md`: the build adds its lines, not this plan.
