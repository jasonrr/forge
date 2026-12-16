# A Merge or Release button that cannot work is grey and says why

**Goal:** a Merge request (Full access and Sandboxed) and a Release request stay one open request. While the tap's own checks would refuse, the engine prints `unready` (the choice, why, stuck) on the request, changes the text it shows, refuses that answer, and says who acts from it. Both Homes draw that button disabled. The hide-and-remake approach of the branch's first three commits goes.

**Design:** `docs/decisions/2026-12-16-merge-button-only-when-mergeable.md`

**Branch:** `fix/merge-button-only-when-mergeable` (draft PR #677; it already holds three commits of the older approach, which Task 1 reverts)

**Verify the whole feature:** `bash scripts/test-engine.sh -q && node --test herdr/mods/forge/*.test.js home/*.test.js && bash hooks/glossary.test.sh`

Rules for every task (the coder sees only its own task, so each task repeats what it needs): engine paths are under `engine/`; read `engine/AGENTS.md` first. Run engine tests only as `bash scripts/test-engine.sh -q tests/<file>.py` from the worktree root, never pytest from the root. Lint: `cd engine && uv run ruff check muster tests`. No AI attribution in a commit message. The word is `unready`; never name the new key or function "blocked" (`GLOSSARY.md` gives that word to how a run stands).

Choices this plan made after its two reviews (2026-12-16), which the design leaves open: (1) `decisions.unready` and `decisions._merge` are not one function: `_merge` works on a live read with retries and a hand-back, so `unready` reads the same constant (`MERGEABLE`) and the same verdict from the saved reading, and Task 3's tests hold the two equal case by case. (2) The saved reading can lag GitHub by up to `CHECKS_SOON` (60 s) while a request is unready. (3) A Sandboxed run's row (the state table's `recommended`) keeps its actor; only its request and button change: issue #684.

Followed: `docs/decisions/2026-12-08-one-answer-who-must-act.md` (the engine says who acts; a surface prints), `2026-12-08-why-carries-the-check-result.md` (`runs/<card>/checks.json`, `decisions.reading`), `2026-12-11-release-now-needs-a-passed-ci-run.md` (`release.tested`), `2026-12-13-home-engine-actions.md` (`actions.js` `answer`). Learnings followed: `docs/learnings.md` "A contract fixture under engine/tests/contract/status/ is checked against what the engine really prints → make the world print it"; "a table of states and moves ships with a walk"; "when a state has the human as its actor, check that Home gives that row a button".

## Task 1
**Revert the three commits of the hide-and-remake approach**

- **Exists because:** the branch holds `track.HELD`, the take-back in `track.sweep` and `release.ci_waits`; the design replaces them, and every later task is written against the code as it is on `main`.
- **Model:** haiku
- **Files:** whatever the three commits touched (`engine/muster/track.py`, `engine/muster/release.py`, `engine/tests/test_track_merge.py`, `test_track_rows.py`, `test_track_walk.py`, `test_release.py`, `test_cards.py`, `docs/learnings.md`, `docs/muster/reference.md`, `docs/muster/setup.md`). Gives the neighbours: these files equal to the merge base with `origin/main`.
- **Steps:**
  1. `git log --oneline origin/main..HEAD` lists, newest first, commits whose subjects are "Learnings of the review of PR #677", "Review of PR #677: a CI wait has an end, and a row says when its checks are not read" and "Home offers Merge and Release only when the tap can work" (and possibly, above them, one commit that adds this plan file and the design file: leave that one alone; when the two files are still untracked, `git revert` does not touch them).
  2. Revert those three, newest first, each as its own commit: `git revert --no-edit <hash>` three times. Do not use `git reset`, and do not force-push.
  3. Check: `git diff $(git merge-base origin/main HEAD) HEAD --stat -- engine docs/learnings.md docs/muster` prints nothing.

**Verify:** `sh -c '! grep -qE "ci_waits|^HELD = " engine/muster/release.py engine/muster/track.py' && bash scripts/test-engine.sh -q tests/test_track_merge.py tests/test_release.py`

## Task 2
**The checks reading keeps GitHub's merge state, is read again sooner while it waits, and the sweep keeps it fresh**

- **Exists because:** `checks.json` holds only a verdict and a sentence, so "blocked by a missing review" reads the same as "checks running"; and a waiting reading is kept 180 s, so a button would stay grey 3 minutes after the checks pass; and nothing reads the checks of a Full access run's open Merge request unless a Home page is open.
- **Model:** sonnet
- **Files:** `engine/muster/decisions.py` (`reading`, `read_checks`, a new constant), `engine/muster/track.py` (`sweep`), `engine/tests/test_track_merge.py`. Gives Task 3: `decisions.checks_file(req)` returns, for the request's head, the keys `head, result, verdict, failed, at, tried` and the two new keys `state` (GitHub's `mergeStateStatus` as read, a string or None) and `waiting` (bool: a check still runs).
- **Steps, test first:**
  1. In `engine/tests/test_track_merge.py` (fixtures `gh`, `sweep(now=NOW)`, `builds()`, constants `RUNNING`, `PASSED` are at the top of the file) add:
```python
def test_the_sweep_keeps_the_reading_of_the_open_merge_request(gh):
    gh.pr.update(mergeStateStatus="DIRTY")
    sweep()
    (req,) = builds()

    def saved():
        got = decisions.checks_file(req)
        return got["verdict"], got["state"], got["waiting"]

    assert saved() == ("no", "DIRTY", False)
    gh.pr.update(mergeStateStatus="CLEAN", statusCheckRollup=RUNNING)
    sweep(NOW + 30)  # any reading is kept CHECKS_SOON at least
    assert saved() == ("no", "DIRTY", False)
    sweep(NOW + 200)
    assert saved() == ("wait", "CLEAN", True)
    gh.pr.update(statusCheckRollup=PASSED)
    sweep(NOW + 230)  # 30 s after a waiting reading: kept
    assert saved()[0] == "wait"
    sweep(NOW + 265)  # 65 s after it: read again (CHECKS_SOON)
    assert saved() == ("green", "CLEAN", False)
```
     Run it: it fails (`KeyError: 'state'`, or no reading at all).
  2. `decisions.py`, next to `CHECKS_OLD = 180`: add `CHECKS_SOON = 60  # s: a reading that is not green (verdict "wait" or "no") is read again after this, so a button is not grey long after the checks passed`.
  3. `decisions.reading(req, pr, now=None)`: the dict it saves is `got = {"head": req["head"], "result": ..., "verdict": verdict, "failed": ..., "at": now, "tried": now}`. Add two keys to that dict: `"state": pr.get("mergeStateStatus"), "waiting": bool(release.rollup(pr)[0])` (`release` is already imported lazily in that function; `release.rollup(pr)` returns `(waiting names, failed names)`). Do not change what `checks_of` returns.
  4. `decisions.read_checks`: its freshness line is `fresh = saved.get("head") == req.get("head") and now - max(saved.get("at", 0), saved.get("tried", 0)) < CHECKS_OLD`. Replace `CHECKS_OLD` there with `(CHECKS_SOON if saved.get("verdict") in ("wait", "no") else CHECKS_OLD)`.
  5. `track.sweep`: inside the `for card, run in records():` `try:` block, directly after the two lines `if answer(run, now)["state"] == "ready":` / `ask_merge(card, run, pr_of(card))`, add the two lines below at the indent of that `if` (not inside it: a later task makes a stuck run read `waiting`, and its request's checks must still be read):
```python
            if req := progress.build_request(card):  # its checks, so the request and the row say what a tap would meet
                decisions.read_checks(req, now)
```
     and at the top of `sweep`, after its docstring and before `now = ...`, add `from . import decisions, progress  # lazy: both import runs`.
  6. Run the test again: it passes. Run lint.

**Verify:** `bash scripts/test-engine.sh -q tests/test_track_merge.py tests/test_decisions.py`

## Task 3
**`decisions.unready` says why a Merge tap cannot work now, and the tap agrees**

- **Exists because:** the request has no way to say "my button cannot work now"; without one function every surface would guess, and the guess would differ from the tap.
- **Model:** sonnet
- **Files:** `engine/muster/decisions.py` (new `unready`, one refusal in `_merge`), `engine/muster/track.py` (new `busy`), `engine/tests/test_track_merge.py`. Takes from Task 2 the saved keys `state` and `waiting`. Gives Tasks 4, 5, 6: `decisions.unready(req, now=None)` returns `None` or `{"label": str, "why": str, "stuck": bool}`; `track.busy(card, now)` returns bool.
- **Steps, test first:**
  1. In `engine/tests/test_track_merge.py` add (`LABEL = "Merge PR #3"`, `CARD`, `NOW`, `RUNNING`, `PASSED` exist at the top; add `FAILED`):
```python
FAILED = [{"__typename": "CheckRun", "name": "ci", "status": "COMPLETED", "conclusion": "FAILURE"}]
UNREADY = [  # (change to the pull request, the agent works, why, stuck)
    ({"statusCheckRollup": RUNNING}, False, "its checks still run", False),
    ({"mergeStateStatus": "DIRTY"}, False, "it conflicts with main", True),
    ({"mergeStateStatus": "BEHIND"}, False, "it is behind main", True),
    ({"statusCheckRollup": FAILED}, False, "the check ci did not pass", True),
    ({"mergeStateStatus": "BLOCKED"}, False, "GitHub blocks the merge: a required check or review is missing", True),
    ({}, True, "the agent works on it", False)]


@pytest.mark.parametrize("change, works, why, stuck", UNREADY)
def test_a_merge_request_says_why_its_tap_cannot_work_and_the_tap_agrees(gh, change, works, why, stuck):
    sweep()
    (req,) = builds()
    assert decisions.unready(req, NOW) is None  # passed checks, a clean merge state, no agent at work
    gh.pr.update(change)
    if works:  # on the real clock: decisions._merge asks track.busy with time.time()
        core.save_json(track.session_dir(CARD) / "a.json", {"state": "working", "at": time.time(), "agent": "claude",
                                                             "address": None, "ask": None, "gone": False})
    sweep(NOW + 200)
    assert decisions.unready(decisions.load(req["id"]), time.time() if works else NOW + 200) == {
        "label": LABEL, "why": why, "stuck": stuck}
    decisions.transition(req["id"], ("open",), "answered", answer={"action": "merge"})
    decisions.execute(req["id"])
    assert gh.merges == []  # the tap refuses what unready named


@pytest.mark.parametrize("state", ["CLEAN", "HAS_HOOKS"])
def test_a_merge_request_whose_tap_can_work_is_not_unready_and_the_tap_merges(gh, state):
    gh.pr.update(mergeStateStatus=state)
    sweep()
    (req,) = builds()
    assert decisions.unready(req, NOW) is None
    decisions.transition(req["id"], ("open",), "answered", answer={"action": "merge"})
    decisions.execute(req["id"])
    assert len(gh.merges) == 1


def test_a_sandboxed_merge_request_is_unready_only_on_a_merge_state_its_tap_refuses(gh):
    req = {"id": "r1", "kind": "build", "run_card": CARD, "head": "h1", "actions": ["merge", "send-back"],
           "choices": [["Merge PR #3", "Send it back"]], "run": {"kind": "adhoc", "base": "main"}}

    def saved(**keys):
        core.save_json(decisions.checks_path(req), {"head": "h1", "result": "x", "verdict": "wait", "failed": None,
                                                    "waiting": False, **keys})

    saved(state="UNSTABLE", verdict="no", failed="lint")  # its tap takes UNSTABLE: GitHub decides on checks
    assert decisions.unready(req) is None
    saved(state="CLEAN", waiting=True)
    assert decisions.unready(req) is None
    saved(state="DIRTY")
    assert decisions.unready(req) == {"label": "Merge PR #3", "why": "it conflicts with main", "stuck": True}
    saved(state="BLOCKED", waiting=True)
    assert decisions.unready(req) == {"label": "Merge PR #3", "why": "its checks still run", "stuck": False}
    assert decisions.unready({**req, "rule": {"state": "wait"}}) is None  # it merges by itself: the engine acts
    saved(head="h0", state="DIRTY")  # a reading of another head says nothing
    assert decisions.unready(req) is None
    assert decisions.unready({**req, "actions": ["send-back"], "choices": [["Send it back"]]}) is None
```
     Run: both fail (`AttributeError: unready`).
  2. `track.py`, directly above `def answer(run, now):`, add:
```python
def busy(card, now):
    """True while an agent of the run is at work on it: a live session that asks, or one that worked within QUIET."""
    return any(s.get("state") == "asking" or (s.get("state") == "working" and now - (s.get("at") or 0) < QUIET)
               for s in sessions(card) if not s.get("gone"))
```
  3. `decisions.py`, directly below `def advised_by(req):` and its body, add (`MERGEABLE`, `checks_file` and `time` already exist in this module):
```python
STUCK_STATE = {"DIRTY": "it conflicts with {base}", "BEHIND": "it is behind {base}"}  # GitHub's merge states no wait clears


def unready(req, now=None):
    """Why a tap on the request's acting choice cannot work now, as {"label": that choice, "why": one line, "stuck":
    True when nothing but a person or an agent changes it}, else None. Saved readings only: no call to GitHub. It names
    what decisions._merge refuses (MERGEABLE; for a Full access run also the checks verdict and an agent at work), so a
    surface draws that button disabled and inbox.answer refuses it with the same words."""
    now = time.time() if now is None else now
    actions = req.get("actions") or []
    if req.get("kind") != "build" or "merge" not in actions or (req.get("rule") or {}).get("state") == "wait":
        return None
    label = ((req.get("choices") or [[]])[0] + [None] * len(actions))[actions.index("merge")]
    run = req.get("run") or {}
    own, base = run.get("kind") == "full-access", run.get("base") or req.get("base") or "its base branch"

    def no(why, stuck):
        return {"label": label, "why": why, "stuck": stuck}

    if own:
        from . import track  # lazy: track imports this module lazily too

        if track.busy(req["run_card"], now):
            return no("the agent works on it", False)
    got = checks_file(req)
    read = bool(req.get("head")) and got.get("head") == req.get("head") and bool(got.get("verdict"))
    state = got.get("state") if read else None
    if own and read and got.get("failed"):
        return no(f"the check {got['failed']} did not pass", True)
    if state in STUCK_STATE:
        return no(STUCK_STATE[state].format(base=base), True)
    if state == "BLOCKED":
        return (no("its checks still run", False) if got.get("waiting")
                else no("GitHub blocks the merge: a required check or review is missing", True))
    if state not in (None, "UNKNOWN", "DRAFT", *MERGEABLE):
        return no(f"GitHub's merge state is {state}", True)
    if own and not read:
        return no("its checks are not read yet", False)
    if own and got["verdict"] == "wait" and got.get("waiting") is False and state != "UNKNOWN":
        return no(f"GitHub's merge state is {state}", True)  # nothing runs and nothing failed (UNSTABLE): no wait clears it
    if own and got["verdict"] != "green":
        return no("its checks still run" if got["verdict"] == "wait" else got.get("result") or "its checks did not pass",
                  got["verdict"] == "no")
    return None
```
     Two facts this code leans on, both true today: a build request's `choices[0][j]` is the label of `actions[j]` (Home reads them that way: `isMerge` in `herdr/mods/forge/model.js`); and `req["run"]["kind"]` is `"full-access"` for every request `track.ask_merge` makes.
  4. `decisions._merge`: find the block that begins `if own:  # a Full access run merges only on passed checks`. As the first lines inside that `if own:`, before `got = reading(req, pr)`, add:
```python
        from . import track  # lazy: track imports this module lazily too

        if track.busy(req["run_card"], time.time()):
            stop("the agent works on it", refused=True)
            return
```
     This is the second guard only: a tap through `muster decisions answer` is refused earlier (Task 4) and its request stays open; here the request ends and a fresh one follows, as for every refusal of `_merge`.
  5. Run the tests: they pass. Run the whole file and lint.

**Verify:** `bash scripts/test-engine.sh -q tests/test_track_merge.py tests/test_decisions.py tests/test_track_walk.py`

## Task 4
**The request list prints `unready` and a text that says so, and `decisions answer` refuses that choice**

- **Exists because:** a surface reads requests only through `inbox.requests` (`muster status --json`); without the key no Home can grey the button, and without the refusal a second surface, an old page or a command line still runs a tap that is then refused later with other words.
- **Model:** sonnet
- **Files:** `engine/muster/decisions.py` (new `shown`), `engine/muster/inbox.py` (`requests`, `answer`), `engine/tests/test_track_merge.py`, `engine/tests/contract/status/files.json`, `engine/tests/contract/status/release.json`, `herdr/mods/forge/contract.test.js`. Takes `decisions.unready(req, now=None)` (returns None or `{"label","why","stuck"}`). Gives Tasks 6 and 7: each request in `muster status --json` has the key `unready` (null or that object) between `card` and `tool`; `decisions.shown(req)` is the one place that changes the shown text, and it calls a module-level function `unready_text(req, text, stop)` that Task 6 extends.
- **Steps, test first:**
  1. In `engine/tests/test_track_merge.py` add (`inbox` and `cli` are imported at the top; `capsys` is pytest's):
```python
def test_an_unready_merge_request_is_listed_with_its_reason_and_its_answer_is_refused(gh, capsys):
    sweep()
    (req,) = builds()
    (listed,) = inbox.requests()
    assert listed["unready"] is None and listed["questions"][0]["text"] == "PR #3 is ready. Merge it?"
    assert list(listed).index("card") + 1 == list(listed).index("unready") == list(listed).index("tool") - 1
    gh.pr.update(statusCheckRollup=RUNNING)
    sweep(NOW + 200)
    (listed,) = inbox.requests()
    assert listed["unready"] == {"label": LABEL, "why": "its checks still run", "stuck": False}
    assert listed["questions"][0]["text"] == "PR #3 is not ready to merge: its checks still run."
    assert decisions.load(req["id"])["questions"][0]["text"] == "PR #3 is ready. Merge it?"  # the saved text stays
    capsys.readouterr()
    assert cli.standalone(["decisions", "answer", req["id"], "--choice", LABEL]) == 1
    assert capsys.readouterr().out.strip() == "Not now: its checks still run"
    assert decisions.load(req["id"])["status"] == "open" and gh.merges == []
    gh.pr.update(statusCheckRollup=PASSED, mergeStateStatus="DIRTY")
    sweep(NOW + 400)
    (listed,) = inbox.requests()
    assert listed["questions"][0]["text"] == ("The agent stopped, and PR #3 cannot merge: it conflicts with main. "
                                              "What should it do?")
```
     Run: it fails (`KeyError: 'unready'`).
  2. `decisions.py`, directly below `unready`, add:
```python
def unready_text(req, text, stop):
    """The question text a person is shown while the request is unready (stop: unready()'s answer)."""
    name = progress.pr_name(req["pr"])
    if (req.get("run") or {}).get("kind") == "full-access":  # its text is one sentence (track.ask_merge): say the other one
        if stop["stuck"]:
            return f"The agent stopped, and {name} cannot merge: {stop['why']}. What should it do?"
        return f"{name} is not ready to merge: {stop['why']}."
    return f"**Not ready to merge:** {stop['why']}.\n\n{text}"


def shown(req, now=None):
    """The request as every surface is shown it: advised(), the key `unready` (unready()'s answer), and, while it is
    unready, no recommended button and a first question text that says why. A copy: the saved request keeps its text."""
    out, stop = advised(req), unready(req, now)
    if not stop:
        return {**out, "unready": None}
    questions = [{**q, "text": unready_text(req, q["text"], stop)} if n == 0 else q
                 for n, q in enumerate(out.get("questions") or [])]
    return {**out, "unready": stop, "recommended": None, "questions": questions}
```
     (`progress` is imported at the top of `decisions.py`.)
  3. `inbox.requests`: it has the line `choices, shown = r.get("choices") or [], decisions.advised(r)`. Change `decisions.advised(r)` to `decisions.shown(r)`. In the dict it appends, change `"card": r.get("card"),` to `"card": r.get("card"), "unready": shown["unready"],` so the key order is `... "recommended", "card", "unready", "tool", "checks", "release"`.
  4. `inbox.answer`: find these lines in its `else:` branch:
```python
        keep = slots(req)
        got = values(req, args, keep)
        if isinstance(got, str):
            return fail(got)
```
     Directly after them, still inside that `else:`, add:
```python
        stop = decisions.unready(req) if args.text is None and req["status"] == "open" else None
        if stop and any(decisions.shape(req, n, value)[0] == stop["label"] for n, value in zip(keep, got)):
            print(f"Not now: {stop['why']}")  # the same words the request shows; nothing ran and it stays open
            return 1
```
  5. Contract. The engine suite compares what the engine prints with the fixtures (`engine/tests/test_contract.py`, worlds in `engine/tests/test_status.py`), so do not guess: run `bash scripts/test-engine.sh -q tests/test_contract.py`, and for each request object in `engine/tests/contract/status/files.json` and `engine/tests/contract/status/release.json` add the key `"unready"` between `"card"` and `"tool"` with the value the failing assertion shows the engine printed (in these worlds: `null`). Then in `herdr/mods/forge/contract.test.js` change `const REQ_TAIL = ["tool", "checks", "release"];` to `const REQ_TAIL = ["unready", "tool", "checks", "release"];` and, in the line that uses it, `.slice(-3)` to `.slice(-4)`.
     Only the files under `engine/tests/contract/status/` are fixtures of the engine's output; `home/fake.js` and `herdr/mods/forge/fake-herdr.js` build their own requests and need no change here.
  6. `engine/tests/test_track_walk.py` `test_the_walk` has these three lines in a row:
```python
    [fresh] = [r for r in builds(card) if r["status"] == "open"]
    gh.pr["statusCheckRollup"] = [{"__typename": "CheckRun", "name": "ci", "status": "COMPLETED", "conclusion": "SUCCESS"}]
    assert tap(fresh)["status"] == "done" and len(gh.merges) == 1
```
     The tap before them was refused by `decisions._merge`, which saved the reading "running", so the fresh request is unready until the checks are read again. Insert between the second and the third line:
```python
    clock[0] += 61
    runs.flush()  # the sweep reads the checks again (CHECKS_SOON)
```
  7. Run `bash scripts/test-engine.sh -q tests/test_track_merge.py tests/test_track_walk.py tests/test_track_reply.py tests/test_track_sweep.py tests/test_inbox.py tests/test_cards.py tests/test_status.py tests/test_contract.py`. A test that taps a Full access Merge request through `decisions answer` and now prints `Not now: its checks are not read yet` made its request with no sweep after it: give it a `sweep(...)` (or `runs.flush()`) before the tap, so the checks are read. Change no other expectation without saying why in the commit message.
  8. Run lint: it passes.

**Verify:** `bash scripts/test-engine.sh -q tests/test_track_merge.py tests/test_track_walk.py tests/test_inbox.py tests/test_contract.py tests/test_status.py && node --test herdr/mods/forge/contract.test.js herdr/mods/forge/model.test.js`

## Task 5
**A Full access run's row says who acts from its Merge request, and a typed note reaches the agent**

- **Exists because:** the row said "Your move: the merge is your decision" while nothing could be tapped, or with no request at all; and a note typed on a Full access Merge request is lost today and ends the request (`decisions._feedback_from_build` > `type_prompt` finds no pane), so the stuck row ("What should it do?") would have no working answer.
- **Model:** sonnet
- **Files:** `engine/muster/track.py` (`ROWS`, `REPLY`, `answer`), `engine/muster/inbox.py` (`answer`), `engine/tests/test_track_rows.py`, `engine/tests/test_track_reply.py`, `engine/tests/test_track_walk.py`. Takes `decisions.unready(req, now)` (None or `{"label","why","stuck"}`), `progress.build_request(card)` (the run's open or answered build request, or None), `track.reply(args)` (`args.card`, `args.text`; prints one line, returns 0 when sent).
- **Steps, test first:**
  1. `engine/tests/test_track_rows.py` has `test_ready_with_check_words(run, monkeypatch)` (helpers `session(name)`, `pr("ready")` which saves head `"h"` and number 7, `got(run)` which returns `(state, actor, why)`). Replace that test with:
```python
def test_ready_says_who_acts_from_the_merge_request(run, monkeypatch):
    from muster import decisions

    session("a")
    pr("ready")
    monkeypatch.setattr(progress, "build_request", lambda card: None)
    assert got(run) == ("ready", "nobody", "PR #7 is ready")  # the sweep has not made the request yet: nothing to tap
    monkeypatch.setattr(progress, "build_request", lambda card: {"head": "old"})  # the request of a head that moved on
    assert got(run) == ("ready", "nobody", "PR #7 is ready")
    monkeypatch.setattr(progress, "build_request", lambda card: {"head": "h"})
    monkeypatch.setattr(decisions, "unready", lambda req, now=None: None)
    assert got(run) == ("ready", "human", "PR #7 is ready: the merge is your decision")
    monkeypatch.setattr(decisions, "unready", lambda req, now=None: {"label": "M", "why": "its checks still run", "stuck": False})
    assert got(run) == ("ready", "nobody", "PR #7 is not ready to merge: its checks still run")
    monkeypatch.setattr(decisions, "unready", lambda req, now=None: {"label": "M", "why": "it conflicts with main", "stuck": True})
    assert got(run) == ("waiting", "human", "PR #7 cannot merge: it conflicts with main")
```
  2. `engine/tests/test_track_reply.py`: below `test_a_merge_request_does_not_stop_a_reply` (fixtures `card`, `fake`; helper `waiting(monkeypatch, card, address=ADDRESS)` puts the run's agent at its prompt; `fake.calls` holds what the multiplexer was asked to type) add:
```python
def test_a_note_on_a_full_access_merge_request_is_typed_to_the_agent_and_the_request_stays(card, fake, monkeypatch):
    waiting(monkeypatch, card, address=ADDRESS)
    core.save_json(runs.run_dir(card["card"]) / "pr.json", {"at": time.time(), "state": "ready", "number": 3,
                                                           "url": "https://github.com/o/r/pull/3", "head": "h1"})
    req = decisions.create("build", card["card"], run={"repo": "o/r", "kind": "full-access"}, head="h1", pr="https://github.com/o/r/pull/3", actions=["merge"],
                           choices=[["Merge PR #3"]], questions=[{"text": "PR #3 is ready. Merge it?", "header": "Build",
                                                                 "multi": False, "options": [{"label": "Merge PR #3", "description": ""}]}])
    assert cli.standalone(["decisions", "answer", req["id"], "--text", "fix the conflict with main"]) == 0
    assert fake.calls == [("prompt", "t1", "fix the conflict with main")]
    assert decisions.load(req["id"])["status"] == "open"
    assert track.answer(runs.load(card["card"]), time.time())["state"] == "ready"  # the note is typed at ready too, not only at waiting
```
     Run both: they fail.
  3. `track.py` `ROWS`: in the tuple, change `("working", "session"), ("ready", "human"),` to `("working", "session"), ("ready", "nobody"), ("ready", "human"),` (`ACTORS = dict(ROWS)` keeps the last pair of a state, so `ACTORS["ready"]` stays `"human"`).
     Also in `track.py`: `REPLY = ("waiting", "working", "idle")` becomes `REPLY = ("waiting", "working", "idle", "ready")` (keep its comment): at `ready` no agent works and no dialog is open, exactly as at `waiting`, and without it the note of a ready Merge request is answered "Not sent: the agent has a dialog open".
  4. `track.answer(run, now)`: (a) change its import line `from . import progress  # lazy: ...` to `from . import decisions, progress  # lazy: both import runs`; (b) change the line `n, age = pr.get("number"), now - seen(last)` to `n, age, actor = pr.get("number"), now - seen(last), None`; (c) replace the branch
```python
    elif pr.get("state") == "ready":
        state = "ready"
        why = f"PR #{n} is ready: the merge is your decision" + progress.checks_tail(progress.build_request(card), now)[1]
```
     with
```python
    elif pr.get("state") == "ready":
        # The human's move only while a tap on the Merge request can work, or nothing but a person changes it (stuck).
        req = progress.build_request(card)
        stop = decisions.unready(req, now) if req and req.get("head") == pr.get("head") else {"why": None, "stuck": False}
        if stop is None:
            state, why = "ready", f"PR #{n} is ready: the merge is your decision"
        elif stop["stuck"]:  # the agent stopped (a working one is the branch above): a Reply or the note sends it back
            state, why = "waiting", f"PR #{n} cannot merge: {stop['why']}"
        else:  # no request yet (the next sweep makes it), or something still runs
            state, actor = "ready", "nobody"
            why = f"PR #{n} is not ready to merge: {stop['why']}" if stop["why"] else f"PR #{n} is ready"
```
     (d) change the last line's `"actor": ACTORS[state]` to `"actor": actor or ACTORS[state]`.
  5. `inbox.answer`: directly after the block Task 4 added (the lines that end `print(f"Not now: {stop['why']}")` / `return 1`), still inside that `else:`, add:
```python
        if kind == "build" and args.text is not None and (req.get("run") or {}).get("kind") == "full-access":
            from . import track  # lazy: track imports decisions lazily too

            # A Full access run has no pane of the engine's and takes no send-back: the note is a Reply, typed into the
            # agent's terminal (track.reply), and the Merge request stays as it is.
            return track.reply(argparse.Namespace(card=req["run_card"], text=args.text))
```
     (`argparse` is imported at the top of `inbox.py`.)
  6. The walk. `engine/tests/test_track_walk.py` `test_the_walk` has these lines:
```python
    hook(monkeypatch, wt, "stop", "s3")
    runs.flush()
    assert seen(card, "ready", "human")["reply"] is False
```
     Replace them with:
```python
    passed, gh.pr["statusCheckRollup"] = gh.pr["statusCheckRollup"], [{"__typename": "CheckRun", "name": "ci", "status": "IN_PROGRESS", "conclusion": None}]
    hook(monkeypatch, wt, "stop", "s3")
    runs.flush()
    assert seen(card, "ready", "nobody")["why"] == "PR #3 is not ready to merge: its checks still run"
    [held] = [r for r in status.snapshot()["requests"] if r["kind"] == "build"]
    assert held["unready"]["why"] == "its checks still run" and tap(held)["status"] == "open" and gh.merges == []
    gh.pr["statusCheckRollup"] = passed
    clock[0] += 61
    runs.flush()
    assert seen(card, "ready", "human")["reply"] is True  # REPLY holds ready now
```
     (`tap(req)` in that file runs `decisions answer <id> --choice "Merge PR #3"` and returns the loaded request; `clock` is the test's fake `time.time`.) Keep every later line of `test_the_walk` as it is (its refused tap still reaches `decisions._merge`: the saved reading is green when it is tapped). In the same file, class `ReleaseGh`, method `opens`: the line `self.prs[url] = {**MergeGh().pr, "number": number, "url": url, "title": f"Change {number}"}` gives every pull request the head `h1`, so a second pull request of the worktree gets no Merge request of its own (`ask_merge` makes one per head) and now reads `ready`, `nobody`; add `, "headRefOid": f"h{number}"` inside that dict. `test_every_row_was_walked` must pass: it holds that every pair of `track.ROWS` was seen. Any other test of the files below that asserts `reply` is False at `ready`, or `("ready", "human")` for a run with no Merge request or no saved checks, is updated to the rule of this task (a `status.snapshot()` taken before the first `runs.flush()` after the pull request became ready has no request yet: `ready`, `nobody`, "PR #n is ready").
  7. Run the three test files and lint: all pass.

**Verify:** `bash scripts/test-engine.sh -q tests/test_track_rows.py tests/test_track_reply.py tests/test_track_walk.py tests/test_track_merge.py tests/test_track_sweep.py tests/test_status.py`

## Task 6
**A Release request is unready while CI has no passed result for its commit, and the row says who acts**

- **Exists because:** "Release now" was offered while CI ran on the merge commit (and for a failed run, and for a commit with no run, #679), and each tap was refused by `release.move`.
- **Model:** sonnet
- **Files:** `engine/muster/release.py` (new `ci_read`, `ci_of`; one call in `releases`), `engine/muster/decisions.py` (`unready`, `unready_text`), `engine/muster/progress.py` (`who_acts`), `engine/muster/states.py` (`WHY`), `engine/muster/track.py` (`ROWS`, `released`), `engine/tests/test_release.py`, `engine/tests/test_track_walk.py`, and the contract fixtures if the engine now prints another `unready` there. Takes: `decisions.unready`/`unready_text`/`shown` and the refusal in `inbox.answer`.
- **Steps, test first:**
  1. In `engine/tests/test_release.py` (fixture `shipped` is the fake GitHub: `shipped.ci[sha] = [deploy_run(status, conclusion)]` sets the CI runs of a commit, a commit not in it passed, `shipped.untested.add(sha)` means no run; helpers `merged_and_asked(shipped, card, number)` returns the id of the change's release request, `changes()`, `opened()`, `deploy_run(status="completed", conclusion="success", n=1)`; `release.NOW == "Release now"`, `release.DONT`) add, next to `test_release_now_is_refused_at_once_while_ci_still_runs`:
```python
def listed(rid):
    return next(r for r in inbox.requests() if r["id"] == rid)


def test_a_release_request_is_unready_while_ci_still_runs(shipped, monkeypatch):
    clock = [time.time()]
    monkeypatch.setattr(time, "time", lambda: clock[0])
    shipped.ci["c7"] = [deploy_run("in_progress", "")]
    rid = merged_and_asked(shipped, "t_1", 7)
    assert listed(rid)["unready"] == {"label": release.NOW, "why": "CI still runs on c7", "stuck": False}
    assert "It cannot be released yet: CI still runs on c7." in listed(rid)["questions"][0]["text"]
    assert "Release it to production now?" not in listed(rid)["questions"][0]["text"]
    assert "Release it to production now?" in decisions.load(rid)["questions"][0]["text"]  # the saved text stays
    del shipped.ci["c7"]
    release.releases()  # read less than CI_AGAIN ago: not read again
    assert listed(rid)["unready"] is not None
    clock[0] += release.CI_AGAIN
    release.releases()
    assert listed(rid)["unready"] is None and "Release it to production now?" in listed(rid)["questions"][0]["text"]
    calls = len(shipped.calls)
    clock[0] += 10 * release.CI_AGAIN
    release.releases()
    assert not any(argv[:3] == ["gh", "run", "list"] for argv, *_ in shipped.calls[calls:])  # a passed commit is not asked about again


def test_a_release_request_whose_ci_failed_or_never_ran_is_stuck(shipped, monkeypatch):
    shipped.ci["c7"] = [deploy_run(conclusion="failure")]
    rid = merged_and_asked(shipped, "t_1", 7)
    stop = listed(rid)["unready"]
    assert stop["stuck"] is True and stop["why"].startswith("CI did not pass on c7 (the workflow deploy ended with: failure, ")
    del shipped.ci["c7"]
    shipped.untested.add("c7")
    clock = [time.time() + release.CI_AGAIN]
    monkeypatch.setattr(time, "time", lambda: clock[0])
    release.releases()
    assert listed(rid)["unready"]["stuck"] is False  # GitHub lists a run some seconds after the push
    clock[0] += release.RUN_GRACE + 1
    release.releases()
    assert listed(rid)["unready"]["stuck"] is True and "no CI run tested c7" in listed(rid)["unready"]["why"]


```
     Do not call `cli.standalone` in this file: it reloads the settings file and drops what the `shipped` fixture set (the refused answer is walked in step 7, whose fixture writes a settings file). `shipped.calls` is the fake's list of calls; look at how the helper `settled()` in this file reads `gh.calls` and match the shape of its entries in the last assertion. The file imports modules as `import muster.adhoc as adhoc`: add `import muster.inbox as inbox` in that style if it is not there. Run: they fail.
  2. `release.py`, directly above `def advance(repo, rec, sha):`, add:
```python
CI_AGAIN = 60  # s between two reads of CI for the commit of an open release request


def ci_read(repo, rec):
    """Save, on the release record, what CI says of the commit of each open release request: rec["ci"] = {sha: {"kind":
    passed, runs, none, unread or failed, "why": tested()'s words or None, "since": when this kind was first read, "at":
    when it was last read}}. decisions.unready reads it, so a surface that lists requests asks GitHub nothing. At most
    one `gh run list` per request in CI_AGAIN, and none once its commit passed."""
    shas = {c["sha"] for c in rec["changes"] if c["state"] == "asked" and c["request"]}
    if standing_sha := shown(rec):
        shas.add(standing_sha)
    old, now, new = rec.get("ci") or {}, time.time(), {}
    for sha in sorted(shas):
        had = old.get(sha)
        if had and (had["kind"] == "passed" or now - had["at"] < CI_AGAIN):
            new[sha] = had  # a passed commit stays passed; any other is asked about once in CI_AGAIN
            continue
        try:
            tested(repo, rec["base"], sha)
            kind, why = "passed", None
        except NoRun as caught:  # before NotYet: it is one
            kind, why = "none", str(caught)
        except Unread as caught:  # before NotYet: it is one
            kind, why = "unread", str(caught)
        except NotYet as caught:
            kind, why = "runs", str(caught)
        except Refused as caught:
            kind, why = "failed", str(caught)
        since = had["since"] if had and had["kind"] == kind else now
        new[sha] = {"kind": kind, "why": why, "since": since, "at": now}
    if new != old:
        rec["ci"] = new
        save(rec)


def ci_of(req):
    """The saved CI reading (ci_read) of a release request's commit, or None."""
    rel = req.get("release") or {}
    return (load(rel.get("repo")).get("ci") or {}).get(rel.get("sha")) if rel.get("repo") else None
```
     (`shown(rec)` in `release.py` returns the commit the standing request names while it can be tapped, else None.)
  3. `release.releases()`: inside its `try:`, directly after the two lines `if outdated(rec):` / `standing(repo, rec)`, at the same indent as that `if`, add `ci_read(repo, rec)  # last: after every request of this pass is made`.
  4. `decisions.unready`: its first check is `if req.get("kind") != "build" or "merge" not in actions or (req.get("rule") or {}).get("state") == "wait": return None`. Directly before that `if`, add:
```python
    rel = req.get("release") or {}
    if req.get("kind") == "question" and rel.get("ask") in ("release", "waiting"):
        from . import release  # lazy: release imports this module

        got = release.ci_of(req)
        if got is None or got["kind"] == "passed":  # no reading: the pass that made the request reads CI right after it (release.ci_read)
            return None
        stuck = got["kind"] == "failed" or (got["kind"] == "none" and now - got["since"] > release.RUN_GRACE)
        return {"label": release.NOW, "why": got["why"], "stuck": stuck}
```
  5. `decisions.unready_text`: as its first lines add:
```python
    rel = req.get("release")
    if rel:
        ask, cannot = f"Release it to {rel.get('branch')} now?", f"It cannot be released yet: {stop['why']}."
        return text.replace(ask, cannot, 1) if ask in text else f"**{cannot}**\n\n{text}"
```
  6. Who acts. `progress.who_acts` has:
```python
    if state == "merged" and actor == "human" and not any(
            r.get("status") == "open" and (r.get("release") or {}).get("ask") not in (None, "merge")
            for r in decisions.for_run_card(run_card)):
        ...
        return "cleanup"
    return actor
```
     Change it so the open release requests are found once, and add the new answer:
```python
    if state == "merged" and actor == "human":
        asks = [r for r in decisions.for_run_card(run_card)
                if r.get("status") == "open" and (r.get("release") or {}).get("ask") not in (None, "merge")]
        if not asks:
            # (keep the existing comment here)
            return "cleanup"
        if all((stop := decisions.unready(r)) and not stop["stuck"] for r in asks):
            return "nobody"  # every Release now waits for CI: nothing for the human to tap yet
    return actor
```
     In `states.py` the dict `WHY` has `("merged", "human"): "merged: the release is your decision",`: add below it `("merged", "nobody"): "merged: it cannot be released yet, CI has no result",`. In `track.py` `ROWS` add `("merged", "nobody")` directly after `("merged", "human")`. In `track.released`, replace the statement that sets `text` with:
```python
    n = change["number"]
    text = said[1] if said else (f"PR #{n} merged · the release is your decision" if actor == "human"
                                 else f"PR #{n} merged · it cannot be released yet" if actor == "nobody" else f"Merged · PR #{n}")
```
     `engine/tests/test_state_walk.py` has, in its helper `says`, `assert actor in ("human", "agent", "session", "coordinator", "engine", "cleanup", None), actor`: add `"nobody"` to that tuple (a Sandboxed run's merged change goes through the same `who_acts`), and do the same for the like assertion in `engine/tests/test_github_walk.py` if it has one.
  7. The walk. In `engine/tests/test_track_walk.py` (it already imports `deploy_run` from `tests.test_release`) add (fixture `ships`: a Full access run with a ready pull request #3 in a repository that deploys from `production`; `s["gh"]` is the fake GitHub with the same `ci` dict as above, the merge commit of PR 3 is `"c3"`; helpers `tap(req)`, `builds(card)`, `passes(s, seconds=180)`, `seen(card, state, actor)`, `asked(card, choice)`):
```python
def test_the_walk_of_a_release_that_waits_for_ci(ships):
    s, card = ships, ships["card"]
    s["gh"].ci["c3"] = [deploy_run("in_progress", "")]
    assert tap(builds(card)[0])["status"] == "done"
    passes(s, 1)
    run = seen(card, "merged", "nobody")
    assert run["text"] == "PR #3 merged · it cannot be released yet"
    [req] = [r for r in status.snapshot()["requests"] if r["release"]]
    assert req["unready"] == {"label": release.NOW, "why": "CI still runs on c3", "stuck": False}
    assert cli.standalone(["decisions", "answer", req["id"], "--choice", release.NOW]) == 1
    del s["gh"].ci["c3"]
    passes(s, 60)
    assert seen(card, "merged", "human")["text"] == "PR #3 merged · the release is your decision"
    asked(card, release.NOW)
    passes(s, 0)
    seen(card, "releasing", "engine")
```  8. Run `bash scripts/test-engine.sh -q tests/test_contract.py tests/test_status.py tests/test_state_walk_words.py`. If a contract test fails because the engine now prints a non-null `unready` for a release request of a world, put the printed value in the fixture (`engine/tests/contract/status/release.json`), as `docs/learnings.md` says: "make the world print it", never the other way round. Run `bash scripts/test-engine.sh -q tests/test_state_walk.py tests/test_github_walk.py tests/test_progress.py tests/test_states.py` too: they hold `who_acts` and `states.WHY`; a failure there that names the pair `("merged", "nobody")` is fixed by the two edits of step 6 and no other.
  9. Run the new tests, the files below and lint: all pass.

**Verify:** `bash scripts/test-engine.sh -q tests/test_release.py tests/test_track_walk.py tests/test_contract.py tests/test_progress.py tests/test_states.py tests/test_cards.py && node --test herdr/mods/forge/contract.test.js herdr/mods/forge/model.test.js`

## Task 7
**Both Homes draw the unready button disabled and refuse its pick**

- **Exists because:** the engine now says which button cannot work; without this both Homes still draw it as a live button, and the tap comes back as a refusal toast.
- **Model:** sonnet
- **Files:** `herdr/mods/forge/model.js`, `herdr/mods/forge/actions.js`, `herdr/mods/forge/main.js`, `home/page.js`, tests `herdr/mods/forge/model.test.js`, `herdr/mods/forge/load.test.js`, `herdr/mods/forge/answer-block.test.js`, `home/answer.test.js`. Read `herdr/mods/forge/AGENTS.md` and `home/AGENTS.md` first: what a screen says comes from `model.js`, never from `main.js` or `home/page.js`; neither Home decides by itself. Takes: each request of `muster status --json` has `unready`: null or `{"label": "<the choice's label>", "why": "<one line>", "stuck": bool}`.
- **Steps, test first:**
  1. Tests. (a) `model.test.js`: the parse function is the exported `runs(status, backend)` of `model.js`. Add a test that `runs({ api: 3, runs: [], requests: [{ id: "q1", kind: "build", run_card: "t_1", questions: [], choices: [["Merge PR #7"]], actions: ["merge"], unready: { label: "Merge PR #7", why: "its checks still run", stuck: false } }] }, "files").requests[0].unready` deep-equals that `unready` object, that the same request without the key parses to `unready: null`, and that `notNow(parsed request)` is `"Not now: its checks still run"`. An existing `deepEqual` of a whole parsed request gains `unready: null`. (b) `load.test.js`: next to the assertion `{ refused: "That choice is not one of this request's." }` (about line 443) add, in the same style and with the same environment helper, that `answer` on a request with `unready: { label: "A", why: "CI still runs on c7", stuck: false }` and `{ picks: ["A"] }` gives `{ refused: "Not now: CI still runs on c7" }` and runs no engine command, and that `{ picks: ["B"] }` (another choice of the request) is not refused for that reason. (c) `home/answer.test.js` (web): `const { req } = setup();` gives a build request whose one choice is `"Merge"`; assert that `requestBlock({ ...req, choices: [["Merge", "Leave it"]], actions: ["merge", "nothing"], unready: { label: "Merge", why: "its checks still run", stuck: false } })` matches `/value="Merge"[^>]* disabled>/` and does not match `/value="Leave it"[^>]* disabled>/`. (d) `answer-block.test.js` (native; helpers from `./fake-herdr.js`): the file's test "two requests that come before the next tap" gets a button with `find(v.h.requestBlock(v.q("q3"), null), "rq-q3-write")` and clicks it with `.click({}, cx)`; a choice button's id is `rq-<request id>-<question index>-<choice index>`. Give the fake's request `unready: { label: <its first choice's label>, why: "x", stuck: false }` (through `v.box.status`, as the test "a later request gets the field of its own kind" changes a request), and assert that a click on `rq-q1-0-0` runs no `herdr.exec` (a disabled `Button` registers no click: if `find(...).click` is then not a function, assert that) while the second choice's button still answers. Run: they fail.
  2. `model.js`: in the request mapping (the object that has `choices: list(q.choices), actions: q.actions ?? null, recommended: q.recommended ?? null, card: q.card ?? null, ...`) add `unready: q.unready && typeof q.unready === "object" && str(q.unready.label) ? { label: str(q.unready.label), why: str(q.unready.why) ?? "", stuck: !!q.unready.stuck } : null,`. Add and export, next to `confirmOf`: `export const notNow = (q) => \`Not now: ${q.unready.why}\`; // the engine's own refusal words (inbox.answer)`.
  3. `actions.js` `answer`: directly after the line `if (typeof input === "function") input = input(q);` (web Home passes a function, so the check must come after it), add `if (q.unready && (input.picks ?? []).flat().includes(q.unready.label)) return { refused: notNow(q) };` and import `notNow` from `./model.js` in the existing import.
  4. `main.js` `requestBlock`: the choice buttons are made by `buttons.child(Button(id(\`${i}-${j}\`), { label, size: "sm", variant: ..., tooltip: hint || undefined, onClick: ... }))`. Add the option `disabled: q.unready?.label === label,` (`Button` in `ui.js` already takes `disabled`: it draws at half opacity and takes no click).
  5. `home/page.js` `requestBlock`: the pick button is `<button class="${rec ? "rec" : "outline"}" name="pick" value="${esc(label)}"${hint ? \` title="${esc(hint)}"\` : ""}>`. Add `${q.unready?.label === label ? " disabled" : ""}` directly before the closing `>`. In the page's CSS, after the rule `button:hover,.btn:hover{background:var(--hover)}`, add `button:disabled{opacity:.5;pointer-events:none}`.
  6. Run all Home tests: they pass.

**Verify:** `node --test herdr/mods/forge/*.test.js home/*.test.js`

## Task 8
**The manual, the glossary and the learnings say the new rule**

- **Exists because:** `docs/muster/reference.md` documents each key of `muster status --json` and when a tap is refused; a surface author reads it, and `GLOSSARY.md` must hold the new word with one meaning.
- **Model:** sonnet
- **Files:** `docs/muster/reference.md`, `docs/muster/setup.md`, `GLOSSARY.md`, `docs/learnings.md`.
- **Steps:**
  1. `docs/muster/reference.md`: (a) in the paragraph on the keys of a request in `muster status --json` (it says the `checks` key is "between `tool` and `release`"), add: "`unready` (between `card` and `tool`): null, or `{label, why, stuck}` while a tap on the choice `label` cannot work now: `why` is one line, and `stuck` is true when nothing but a person or an agent changes it. While it is set, `recommended` is null, the first question's text says why, and `muster decisions answer` refuses that choice with `Not now: <why>` (exit 1; the request stays open). A Merge request is unready on a merge state its tap refuses, and for a Full access run also while its checks have not passed or its agent works on it. A Release request's `Release now` is unready until CI passed on its commit." (b) in the same paragraph, where it lists what `runs/<card>/checks.json` keeps, add the keys `state` (GitHub's merge state) and `waiting`, and that a reading that waits is read again after 60 s. (c) in the Release requests table, the row `Release`: after "Refused when that commit's CI run failed, was cancelled, still runs or does not exist" add "; while that is so the request's `unready` says it and the button is disabled". (d) the long sentence on the keys of a run lists a Full access run's states ("first row that holds: a merged pull request (below), `ended` ..., `asking` ..., `working` ..."). In its clause for `ready`, say: "`ready` (human while a tap on its Merge request can work; nobody while that request is unready and not stuck, or is not made yet); a ready pull request whose request is stuck reads `waiting` (human), `PR #n cannot merge: <why>`". In the text on a merged pull request ("human while its Release request is open, otherwise cleanup" or like words), say: "human while a Release request of it is open and its `Release now` can be tapped or is stuck; nobody while every one of them waits for CI; otherwise cleanup". Also say there that `reply` is true at `ready`.
  2. `docs/muster/setup.md`, in "merge, release and the live check", after the sentence that begins "**One change.** A merged piece of work asks `Release now` or `Don't release`.": add "While CI has no passed result for the merge commit, `Release now` cannot be tapped and the request says why."
  3. `GLOSSARY.md`: add an entry directly after the entry `**Release request**:` (and its lines), in that entry's form: "**Unready request**: an open request whose acting choice (Merge, Release now) cannot work now. The engine says so in its `unready` key, with the reason; a surface draws that button disabled. _Avoid_: blocked request (blocked is how a run stands), disabled request."
  4. `docs/learnings.md`: append at the end, with a blank line before the heading:
```
## merge-button-only-when-mergeable (PR #677, 2026-12-16)

- muster: a request was made from one fact (the pull request is ready; the change is merged) while its tap checked more (checks, the merge state, CI's result) → Home showed a Merge or Release button that was refused. Hiding the request until the tap can work was the wrong fix: it needs a take-back, a re-make and time limits, and has no place for the reason. The request stays, and the engine says in one key (`unready`) which choice cannot work now and why; the row's actor and the answer's refusal read the same function.
- muster: a typed note on a Full access run's Merge request went down the Sandboxed send-back path, found no pane, was lost and ended the request → a path written for one kind of run must be checked for the other kind before a new screen leans on it.
```
  5. Run `bash hooks/glossary.test.sh`.

**Verify:** `bash hooks/glossary.test.sh && grep -q "unready" docs/muster/reference.md && grep -q "Unready request" GLOSSARY.md && grep -q "PR #677" docs/learnings.md`

## Not in this plan

- A Sandboxed run's row: the state table's `recommended` keeps the actor `human` while its Merge button is unready (issue #684). Its request and its button follow this plan.
- A Sandboxed Merge tap is not stopped by running checks when GitHub's merge state lets it merge: the tap works, so the button is live.
- A way to release a `[skip ci]` commit: its button is disabled with the reason (closes #679 as designed).
- Roll back and the other release requests.
- The engine sending a stuck agent back by itself.
