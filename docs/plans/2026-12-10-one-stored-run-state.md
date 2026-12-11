# Stored run state becomes the truth (pull request 3 of 3 for #388)

**Design:** `docs/decisions/2026-12-10-one-stored-run-state.md`

Goal: a Sandboxed run's stored state (`run.json["state"]`) becomes what status and Home show. Every move the code makes goes through `states.move`. The tests compare the stored state with the state the records read after every step. Changes made outside muster (a hand Archive, a merge on GitHub) are read on each flush. The `pipeline.json` copy ends. Source: issue #480 (its three tasks, reviewed 2026-12-10), the two strict xfails PR #482 left in `engine/tests/test_move_crash_walk.py` (`KNOWN`), issue #488 (three pairs in `states.DIFFERS_MOVES`) and issue #490.

Branch: `feat/p3-stored-run-state-becomes-the-truth-pu`

Whole-feature verify: `bash scripts/test-engine.sh && (cd engine && uv run ruff check muster tests) && bash hooks/glossary.test.sh`

Code paths in the tasks are relative to `engine/` unless they start `docs/`, `GLOSSARY.md` or `scripts/`. Run every test with `bash scripts/test-engine.sh <files>` from the worktree root, never pytest from the root (`AGENTS.md`). The engine rules in `engine/AGENTS.md` apply.

Prior art followed (read these before you start a task):
- `docs/learnings.md` "muster: one-stored-run-state (#482)" (~:798): grep every writer before you make one function the only writer; run "check each pair against MOVES and DIFFERS" while you plan; a crash walk made from MOVES finds what hand-picked kill points miss.
- `docs/learnings.md` "muster: one-run-state (#390)" (~:717) and "run-state-five (#407)" (~:734): ship a walk per move; a fix can make a move the table does not list, so run the state check on every probe.
- `docs/learnings.md` "one-run-id (#481)" (~:815): a repeat of this pull request's own fault in its own files is fixed on the branch, not filed.
- `docs/decisions/2026-12-07-one-run-state.md` (the STATES and MOVES tables) and `docs/decisions/2026-12-10-one-stored-run-state.md` (this design, with its Deviations list from PR #482).

Facts found while planning (verified in the code on `55a0afa`):
- `states.settle` (`muster/states.py` ~:633) already compares stored and read for every run in `runs.flush` and records the run problem `differs` (text `stored <a>, read <b>`) once it lasts `SETTLE` seconds, and clears it when they agree. Issue #480's Task 1 asked for this in `states.check`; it exists, so this plan does not build it again.
- `states.read` reads the steps record from `run.json["pipeline_state"]`, not from `pipeline.json`. The only writers of `pipeline.json` are `pipeline.copy` (`muster/pipeline.py` ~:640, called by `pipeline.save` ~:637 and by `adhoc.launch_run` ~:919). The only reader that brings it in is `runs.fold` (`muster/runs.py` ~:105).
- `states.MOVES` has `merging > merged` but no row `recommended > merged`. The design's sentence "Merged is recommended → merged" needs that row; it is Task 4's, with the human's answer below.
- No Sandboxed run was live on this machine on 2026-12-10 (01:25 UTC): `muster status --json` listed five Sandboxed runs, all at merged, finished or gone, each with a dict `"state"` that adopt stored and `problems` empty. Two moved `merged > gone` through cleanup (count 1). One shows `run_state: merged` in status while its stored name is `gone`: Task 5 makes status show the stored name.

Decisions by the human used here:
- 2026-12-10 (issue #480, Task 2): rows `finished > merged`, `finished-skipped > merged`, `revising > merged` are added. A pull request closed outside muster stays a run problem.
- #488 (the human, 2026-12-10, "488: A A A"): all three pairs become rows of `MOVES`, each with a walk (Task 2). `recommended > merged` (the human, 2026-12-10, "rec>merged: add"): a fourth row for a merge outside muster (Task 4).

## Task 1
**working > working is one move**

- **Exists because:** `pipeline.goto` changes the step with a plain `save`, so the move `working > working` of `states.MOVES` never goes through `states.move`; `tests/test_move_crash_walk.py` keeps it as a strict xfail (`KNOWN`), keyed to #480.
- **Model:** sonnet
- **Files:** `muster/pipeline.py` (`goto`, ~:1759), `tests/test_move_crash_walk.py` (`KNOWN`, ~:26), `tests/test_state_walk.py` (`test_working_to_working`, ~:192).
- **Interfaces:** uses `pipeline.move(run, state, to, args, names)` (~:1008: it applies `args["patch"]` to `state`, and with `"save_step"` in names saves every key the step changed, so an `"at"` the caller set lands in the same save) and the effect `save_step` (`muster/effects.py` ~:147). Follows the pattern of `pipeline.build_finish` (~:2503) and the PR #482 rule that a write whose run is not at the expected stored state goes on outside a move (design, Deviations T4).
- **Steps, test first:**
  1. In `tests/test_move_crash_walk.py`, delete the line `("working", "working"): "#480: pipeline.advance starts the next step with no move",` from `KNOWN`. In `tests/test_state_walk.py` `test_working_to_working`, add as its first line `count = states.stored(br["card"])["count"]` and as its last line `assert states.stored(br["card"])["count"] > count and states.stored(br["card"])["next"] is None  # the step change was a move`. Run the Verify command: the case `working-working-0` and the walk fail.
  2. Replace `goto` in `muster/pipeline.py` with:
```python
def goto(run, state, step):
    """A transition: the step, and any "at" the caller changed, land in one save with the sessions cleared; begin then
    starts the new step's sessions (advance repeats it). A crash after the save leaves only the old tabs open, never a
    new step judged by the old sessions. For a run stored working the save is the move working > working (#480)."""
    old = state["sessions"]
    patch = {"step": step, "idle_since": None, "sessions": []}
    if (states.stored(run["card"]) or {}).get("name") == "working":
        if move(run, state, "working", {"patch": patch}, ["save_step"]) is False:
            return  # refused, or the save failed: nothing starts; the next flush finishes the move or tells
    else:  # stored elsewhere, or no stored state: the step alone, as before stored states
        state.update(patch)
        save(run["card"], state)
    close_tabs(run, old)
    clear_blocked(run)
    begin(run, state)
```
  3. Run the Verify command. If any other test now fails because the step change is a move (a test that counts `pipeline.save` calls, for example), fix the test only when it asserted the old write itself; otherwise fix the code.
- **Verify:** `bash scripts/test-engine.sh tests/test_move_crash_walk.py tests/test_state_walk.py tests/test_pipeline_loop.py tests/test_pipeline_runs.py`

## Task 2
**The three moves of #488**

- **Exists because:** `states.DIFFERS_MOVES` lets three moves the code makes pass `states.legal` with no row in `MOVES`, so no walk and no crash walk covers them (#488).
- **Model:** sonnet
- **Files:** `muster/states.py` (`STATES` row `deciding-merge` ~:57, `MOVES` ~:82, `DIFFERS_MOVES` ~:476), `muster/decisions.py` (comments that name #488 at ~:1198, ~:1227, ~:1570), `muster/pipeline.py` (comment ~:2501), `tests/test_state_walk.py`, `tests/test_move_crash_walk.py` (imports), `tests/state_known.py` (`KNOWN` and `MOVES_KNOWN` entries keyed 488).
- **Interfaces:** `states.legal(name, to)` reads `MOVES` and `DIFFERS_MOVES`. `tests/test_state_walk.py`'s `@walks(a, b)` registers a walk in `WALKED` by function name; `tests/test_move_crash_walk.py` runs every pair of `MOVES` through its walk with kill points, resolving the walk's fixtures by name with `request.getfixturevalue`, so every fixture a walk takes must be imported into that module.
- **Steps, test first:**
  1. In `tests/test_state_walk.py`, after `test_any_to_gone_by_hand`, add three walks that run the tests PR #482 wrote for these moves (a lazy import inside each avoids an import cycle: those modules import from this one):
```python
@walks("merging", "finished")
def test_merging_to_finished(recommended_run):
    from tests.test_moves_requests import test_a_merge_its_refusal_check_stops_ends_finished as walk

    walk(recommended_run)


@walks("finished", "revising")
def test_finished_to_revising(ship, tmp_path, monkeypatch):
    from tests.test_moves_requests import test_a_send_back_retried_after_a_failed_delivery_stores_revising as walk

    walk(ship, tmp_path, monkeypatch)


@walks("deciding-merge", "revising")
def test_deciding_merge_to_revising(yship):
    from tests.test_moves_pipeline import test_at_yolo_the_agent_s_send_back_stores_revising as walk

    walk(yship)
```
     Run `bash scripts/test-engine.sh tests/test_state_walk.py`: `test_every_move_is_walked` fails (a walk for a move MOVES lacks).
  2. In `muster/states.py` add to `MOVES`, each after the rows with the same `from`:
     - `("merging", "finished", "A Merge tap its refusal check stopped (the pull request closed, its head moved, a draft), or a recover that cannot read GitHub. After: the build request failed, and no fresh card follows."),`
     - `("finished", "revising", "A send-back retried after its first delivery failed reached the agent. After: the feedback request is done and the revision is due."),`
     - `("deciding-merge", "revising", "At yolo the run's own agent sent it back, and the send-back reached the agent. After: the run card is done and the revision is due, with no review touch."),`
     Make `DIFFERS_MOVES` empty (`DIFFERS_MOVES = {}`), keeping its comment. In the `deciding-merge` row of `STATES` change `"build": ("none", "open", "waiting")` to `"build": ("none", "open", "waiting", "sent-back")`: inside the build step the agent's send-back is delivered before `build_finish` moves the run, and that mix (card ready, step build, build sent-back) is still deciding-merge, not an illegal mix.
  3. In `tests/state_known.py` remove the `KNOWN[...test_at_yolo_the_agent_s_send_back_stores_revising]` entry and both `MOVES_KNOWN` entries (leave `MOVES_KNOWN = {}` with its comment). In `muster/decisions.py` and `muster/pipeline.py` change the comments that say "#488" so they name the row instead (for example `# merging > finished`).
  4. In `tests/test_move_crash_walk.py` the walks' fixtures `recommended_run`, `ship` and `yship` are already imported; check, and import any that is not.
  5. Run the Verify command. Each new pair's crash cases (`merging-finished-0` … `-8`, and the other two) must pass: a death after the move's `next` is saved, or after any effect, is finished by one flush with no second open card. A failing case is a code fault: fix it in the code, not in the walk.
- **Verify:** `bash scripts/test-engine.sh tests/test_state_walk.py tests/test_move_crash_walk.py tests/test_moves_requests.py tests/test_moves_pipeline.py tests/test_states.py`

## Task 3
**A run with no stored state never gets a second card (#490)**

- **Exists because:** for a run with no stored state, `decisions.settled` runs the effects (the fresh card) before it ends the old request, and `effects.make_request` gives a random id when the move number is 0, so two concurrent movers make two cards (#490).
- **Model:** sonnet
- **Files:** `muster/decisions.py` (`settled`, ~:798), `muster/effects.py` (`make_request`, ~:77), `tests/test_moves_requests.py`.
- **Interfaces:** `decisions.move_rid(card, n)` (~:64) is the first 16 hex of sha256 of `f"{card}-m{n}"`; `decisions.create(kind, card, rid=...)` returns the request that exists under that id, open or archived, and writes nothing. Follows the pattern of a move's request id (design, "One move").
- **Steps, test first:**
  1. Add to `tests/test_moves_requests.py` (it imports `decisions` and `runs` already; add `import muster.states as states`; the fixture `recommended_run` is imported at the top of the file, as its other tests use it):
```python
def test_two_movers_of_a_run_with_no_stored_state_make_one_card(recommended_run, monkeypatch):
    """#490: both movers read the request open and run the effects; the second finds the first one's card."""
    card = recommended_run["card"]
    with states.lock(card):
        runs.save_key(card, "state", "launched")  # an old run: its state is a launch outcome string, stored() is None
    [req] = [r for r in decisions.for_run_card(card, "build") if r["status"] == "open"]
    fresh = {"request": decisions.fresh_request(req, "a test")}
    real = decisions.transition
    monkeypatch.setattr(decisions, "transition", lambda *a, **k: (decisions.load(req["id"]), False))  # the other mover won
    decisions.settled(req, ("open",), "failed", {"outcome": "x"}, "finished", ("recommended",), fresh, ["make_request"])
    monkeypatch.setattr(decisions, "transition", real)
    decisions.settled(req, ("open",), "failed", {"outcome": "x"}, "finished", ("recommended",), fresh, ["make_request"])
    assert len([r for r in decisions.for_run_card(card, "build") if r["status"] == "open"]) == 1
```
     Run it: it fails with 2 open build requests.
  2. In `decisions.settled`, in the `if unrecorded:` branch, after the status check and before the loop, add:
```python
        args = {**(args or {}), "rid": move_rid(card, f"r{req['id']}")}  # a second mover makes the same card (#490)
```
     In `effects.make_request` change `rid=decisions.move_rid(card, n) if n else None` to `rid=decisions.move_rid(card, n) if n else args.get("rid")`, and add to its docstring: "With no move (n 0), args "rid" when given (decisions.settled), so a second mover finds the first card."
  3. Run the Verify command.
- **Verify:** `bash scripts/test-engine.sh tests/test_moves_requests.py tests/test_move_crash_walk.py`

## Task 4
**Changes no step made are read on each flush and become moves**

- **Exists because:** a hand Archive or a merge on GitHub changes no record muster writes, so the stored state would stay wrong for ever; and `any > gone` is a strict xfail in `tests/test_move_crash_walk.py` (`KNOWN`, #480) because no code of muster's makes it.
- **Model:** sonnet
- **Files:** `muster/states.py` (new `outside`, `clear` gets a `suffix` argument, four new rows of `MOVES`), `muster/effects.py` (new effect `note_merged`), `muster/release.py` (`tapped`, ~:216), `muster/runs.py` (`flush`, ~:407), new `tests/test_outside.py`, `tests/test_state_walk.py`, `tests/test_move_crash_walk.py`, `tests/test_github_walk.py`.
- **Interfaces:**
  - `states.outside(card, cards)`: called by `runs.flush` for each Sandboxed run right after `states.settle(card, board())`, in its own `try: ... except Exception as error:  # noqa: BLE001 - reading outside changes never stops a flush` that logs `log(f"{card} outside: {error}")`, the way settle's call is wrapped. `cards` is `board()`.
  - `pulls.of_branch(repo, branch)` (`muster/pulls.py` :19) returns the branch's own pull requests, newest first, each with `number`, `url`, `state` (OPEN, CLOSED, MERGED), `headRefOid`, `baseRefName`, and raises `core.CommandError` when gh fails. The run's pull request link is `release.pr_of(card, run)` (`muster/release.py` ~:241: the steps record's `pr` for a pipeline run, the `activity/review` file for a role run). The branch is `run["launch"]["branch"]` (as `status.entry` reads it).
  - `states.build_fact` reads a run's newest build request; an outcome that starts `"✅ Merged"` on a done build request is the fact `merged`, which the `merged` row of `STATES` needs. So the move to merged records the merge as such a request, or the conftest and settle comparison reads finished and reports `differs`.
  - A move from `merging` is not read here: a merge in flight is ended by `decisions` (`_recover` reads GitHub, ~:1646). A move from `deciding-merge` is not read either: the pipeline's build step owns it. This narrows issue #480's list (it named `merging` and `deciding-merge`).
- **Steps, test first:**
  1. New `tests/test_outside.py`, with the imports of `tests/test_github_walk.py` lines 41-71 copied as they are (they bring `ship` and every fixture it needs: `br`, `env`, `pipe`, `board`, `clone`, `srt`, and `finished_run`, `recommend`, `PR`), plus `from tests.test_github_walk import flush, hand_merge`, `from tests.test_state_walk import skipped  # noqa: F401 - fixture`, `import muster.core as core`, `import muster.pulls as pulls`, `import muster.release as release`, `import time`:
     - `test_a_hand_archive_is_the_move_to_gone(br)`: assert `states.stored(br["card"])["name"] == "working"`; `core.kanban("archive", br["card"])`; `flush()`; assert the stored name is `gone` and `next` is None.
     - `test_a_merge_on_github_is_the_move_to_merged(ship, tmp_path)`: `finished_run(ship)`; `recommend(ship, tmp_path)`; `hand_merge(ship["gh"])`; `flush()`; assert the stored name is `merged`, `states.name(states.facts(states.read(ship["card"], states.board())), 0)[0] == "merged"`, and no build request of the run is open.
     - `test_a_closed_pull_request_is_a_problem(ship, tmp_path)`: as above to recommended; `ship["gh"].prs[PR].update(state="CLOSED")`; `flush()`; assert the stored name is still `recommended` and `runs.load(ship["card"])["problems"]` has one entry with kind `refused` whose text ends `"outside muster"`; then `ship["gh"].prs[PR].update(state="OPEN")`; `flush()`; assert that entry is gone.
     - `test_a_finished_run_asks_github_every_tenth_minute_after_an_hour(ship, monkeypatch)`: `finished_run(ship)`; `card = ship["card"]`; set the stored `since` two hours before a fake clock (`with states.lock(card): states.write_state(card, since=600 * 1000 - 7200)`); count calls with `calls = []` and `monkeypatch.setattr(pulls, "of_branch", lambda repo, branch, env=None: calls.append(branch) or [])` (import `muster.pulls as pulls`); `monkeypatch.setattr(states.time, "time", lambda: 600 * 1000 + 60)` (minute 10001: not a tenth minute) and call `states.outside(card, states.board())`: `calls == []`; then `lambda: 600 * 1000` (minute 10000, a tenth minute) and call it again: `len(calls) == 1`.
     Run them: they fail (`states.outside` does not exist).
  2. In `muster/states.py`:
     - Add to `MOVES` (the human's yes, 2026-12-10), after the rows with the same `from`: `("finished", "merged", MERGED_OUTSIDE)`, `("finished-skipped", "merged", MERGED_OUTSIDE)`, `("revising", "merged", MERGED_OUTSIDE)`, `("recommended", "merged", MERGED_OUTSIDE)`, with, above `MOVES`: `MERGED_OUTSIDE = "The pull request was merged outside muster (states.outside reads GitHub). After: its open build request is stale and a done one reads merged."`
     - Change `clear(card, kind)` to `clear(card, kind, suffix="")`: it removes only the problems of that kind whose text ends with `suffix` (both the `gone` set and the kept list use `p["kind"] == kind and p["text"].endswith(suffix)`). Every existing caller passes no suffix and keeps its behaviour.
     - Add after `settle`:
```python
ASKS = ("recommended", "finished", "finished-skipped", "revising")  # stored states whose pull request outside() reads
OUTSIDE = "outside muster"  # the end of the text of a problem outside() records


def outside(card, cards):
    """Changes no step of muster's made, read once a flush (design: "Changes no step made"). The run card archived by
    hand is the move any > gone. The run's pull request merged on GitHub is the move to merged. Closed, or a newer pull
    request on the branch, has no row in MOVES (#413 #441 #458 #225): a run problem, and the stored state stays; it is
    cleared once the pull request is open again. cards: board(), read once per flush."""
    from . import cards as cards_  # lazy: see told_path; renamed, the parameter is cards
    from . import core, pulls, release, runs

    state = stored(card)
    if state is None or state.get("name") is None or state.get("next") is not None:
        return  # no stored state, unread, or a move cut off: settle finishes it first
    if next(s["actor"] for s in STATES if s["name"] == state["name"]) is None:
        return  # an end state
    if (cards.get(card) or {}).get("status", "archived") == "archived":  # board() leaves archived cards out
        try:  # confirmed by one read of the card itself: gone is an end, and a board read can miss a card
            archived = cards_.status(card) == "archived"
        except core.CommandError:
            archived = False  # unknown to the board: not a hand Archive
        if archived:
            move(card, "gone")
        return
    run = runs.load(card)
    url = release.pr_of(card, run) if state["name"] in ASKS else None
    if not url:
        return
    now = time.time()
    # ponytail: one gh call a flush for a recommended run, and for the others in their first hour; then every tenth
    # minute. A webhook would be the upgrade.
    if state["name"] != "recommended" and now - state["since"] >= 3600 and int(now // 60) % 10:
        return
    try:
        found = pulls.of_branch(run["repo"], run["launch"]["branch"])
    except core.CommandError:
        return  # GitHub unread: the next flush asks again
    number = int(url.rstrip("/").rsplit("/", 1)[-1])
    mine = next((p for p in found if p["number"] == number), None)
    if mine is None:
        return
    newest = max(found, key=lambda p: p["number"])
    if mine["state"] == "MERGED":
        move(card, "merged", {"url": mine["url"], "head": mine.get("headRefOid"), "base": mine.get("baseRefName")},
             ["note_merged"])
    elif mine["state"] == "CLOSED":
        problem(card, "refused", f"pull request {number} CLOSED {OUTSIDE}")
    elif newest["number"] != number:
        problem(card, "refused", f"pull request {newest['number']} {newest['state']} {OUTSIDE}")
    else:
        clear(card, "refused", OUTSIDE)
```
       `board()` leaves archived cards out on both backends (`files_backend.cards` is filtered in `states.board`, and `hermes_private.task_rows` filters `status != 'archived'`), so the `.get("status", "archived")` default is what reads a missing card as archived; keep it. `cards.status(card)` (`muster/cards.py:16`, `kanban show`) confirms it before the move, because `gone` is an end state and every later move from it is refused. If an existing test now moves a run to gone because the fake board has no card for it, give that test's run a card on the fake board; do not weaken the check.
  3. In `muster/effects.py`, after `make_request`, add:
```python
@effect("checked")
def note_merged(card, args, n):
    """A pull request merged outside muster, recorded where states.build_fact reads it: each open or answered build
    request ends stale, then a done build request (id decisions.move_rid, so a replay finds it) says merged. Its
    answer "by": "outside" keeps release.tapped from reading it as muster's own merge."""
    from . import decisions  # lazy: see the module docstring

    for r in decisions.for_run_card(card, "build"):
        if r["status"] in ("open", "answered"):
            decisions.transition(r["id"], ("open", "answered"), "stale",
                                 outcome="The pull request was merged outside muster.")
    req = decisions.create("build", card, rid=decisions.move_rid(card, n), status="done", pr=args["url"],
                           head=args["head"], base=args["base"], answer={"by": "outside"},
                           outcome=f"✅ Merged outside muster\n{args['url']} was merged on GitHub, not by muster.")
    decisions.save(req)  # create writes to decisions/; a done request belongs in archive/
```
  4. In `muster/release.py` `tapped`, return False for that request, so a run finished with skipped work and merged by hand is still never enrolled (#395), unless one of the run's build requests ever reached `executing` (a Merge tap whose read-back failed: muster merged it, #378). Add a test of both cases to `tests/test_outside.py`: a hand merge of a `skipped` run leaves `release.tapped(card)` False; the same after a build request of the run has an audit entry with step `executing` gives True.
```python
    reqs = decisions.for_run_card(run_card)
    builds = [r for r in reqs if r.get("kind") == "build"]
    outside = bool(builds) and (builds[0].get("answer") or {}).get("by") == "outside"
    # a Merge tap whose read-back failed, then read merged by states.outside: muster's own merge after all (#378)
    executed = any(a.get("step") == "executing" for r in builds for a in r.get("audit", ()))
    return states.build_fact(None, reqs) == "merged" and (not outside or executed)
```
  5. In `muster/runs.py` `flush`, right after the `states.settle` try block, add:
```python
                try:  # a hand Archive, or the pull request merged or closed on GitHub
                    states.outside(card, board())
                except Exception as error:  # noqa: BLE001 - reading outside changes never stops a flush
                    log(f"{card} outside: {error}")
```
   (`board` there is the flush's `functools.cache(states.board)`: one board read per pass.)
  6. Walks, in `tests/test_state_walk.py`:
     - Change `test_any_to_gone_by_hand`: after `core.kanban("archive", br["card"])` call `runs.flush()` (import `muster.runs as runs` if the file does not), then assert `state_of(br["card"]) == "gone" and states.stored(br["card"])["name"] == "gone"`.
     - Add four walks, each `@walks(<from>, "merged")`, each with `from tests.test_github_walk import hand_merge` inside its body (lazy: that module imports this one): `test_finished_to_merged_outside(ship)` (`finished_run(ship)`), `test_recommended_to_merged_outside(recommended_run)`, `test_finished_skipped_to_merged_outside(skipped)`, `test_revising_to_merged_outside(revising_run)`; each then does `hand_merge(p["gh"])`, `runs.flush()`, and asserts `state_of(card) == "merged"` and the stored name `merged`.
     - In `tests/test_move_crash_walk.py` delete the `("any", "gone")` line from `KNOWN` (leave `KNOWN = {}` with its comment) and add `revising_run` to the import from `tests.test_state_walk`.
  7. `tests/test_github_walk.py`: the probes of the event `merged_by_hand` from `finished` (#413), `finished-skipped` (new), `recommended` (#336) and `revising` (new) now expect `"merged"` with actors `NOBODY` (the `merged` state with no release change acts `cleanup`) and lose their xfail reason. `revising-blocked` (#397, stored asking) and every closed, reopened, queued or new pull request probe keep theirs. Change the docstring table rows to match (`holds`, and the issue the walk now fixes). If a probe that now holds fails on an assertion that is not its own (who acts, the words), read `says()` in `tests/test_state_walk.py` and fix the code.
  8. Run the Verify command, then `bash scripts/test-engine.sh tests/test_release.py tests/test_cleanup.py` (the merged runs reach the release pass and cleanup).
- **Verify:** `bash scripts/test-engine.sh tests/test_outside.py tests/test_github_walk.py tests/test_fail_forever_walk.py tests/test_state_walk.py tests/test_move_crash_walk.py`

## Task 5
**The stored state is the truth, the read state is the check, and the first read of an old run**

- **Exists because:** until status shows the stored state and every test compares the two, a step that forgot `move` goes unseen; and an unread run (stored name `None`) has no way out but archive.
- **Model:** opus
- **Files:** `muster/states.py` (new `truth`), `muster/status.py` (`entry`, ~:64), `muster/cli.py` (`recover` subparser, ~:30), `muster/intake.py` (`recover`, ~:424), `muster/adhoc.py` (`recover`, ~:1045), `tests/conftest.py` (`state_problems` fixture, ~:124-296), `tests/state_known.py` (new `DIFFERS_ARTIFICIAL`), new `tests/test_stored_state.py`, and any step a `differs` found in step 5 points to.
- **Interfaces:**
  - `states.truth(card, got)` takes `check()`'s tuple `(state, actor, problem, facts, age)` and returns it with the stored name as the state for a run that has one. `status.entry` calls it right after its `states.check` (~:81) and uses the result everywhere it used `got` (`run_state`, `progress.who_acts`, `progress.why_line`, the shown problem, `progress.state(..., got=got)`). `progress` itself computes no state: it reads `got` (`who_acts` ~:395 calls `states.acts` on `got[0]`), so it needs no change. A Full access run never reaches it (`status.ours`, ~:50). `states.sweep` and `settle` keep the read state: they are the check.
  - `muster recover <card> --state <name>`: `cli.py` adds `p.add_argument("--state")` after `--adopt`; `intake.recover` passes `getattr(args, "state", None)` to `adhoc.recover` as keyword `state=` (eight existing tests build `argparse.Namespace(card=, resend=, adopt=)` with no `state`: `tests/test_hold.py`, `tests/test_core.py`, `tests/test_runs.py`); `adhoc.recover(card, resend=False, adopt=False, state=None)`.
  - `tests/state_known.py` `DIFFERS_ARTIFICIAL`: node id → one sentence, for a test that changes records by hand with no move, so its stored and read states differ on purpose. Same rules as `ARTIFICIAL`: listed and not seen fails, seen and not listed fails.
- **Steps, test first:**
  1. New `tests/test_stored_state.py`, using the fixture `br` (a pipeline run stored working) imported as `tests/test_state_walk.py` imports it, and `status.snapshot()` as `tests/test_status.py` reads a run's row:
     - `test_status_shows_the_stored_state`: with `br` stored working, set the stored name by hand to `asking` (`with states.lock(card): states.write_state(card, name="asking")`); the run's status row has `run_state == "asking"` and `actor == "human"`; then `runs.flush()` with `states.SETTLE` 0 (conftest sets it) records a `differs` problem `"stored asking, read working"` and the row still says asking.
     - `test_an_unread_run_takes_recover_state`: set the stored name to `None` the way `adopt` does (`write_state(card, name=None)` plus `states.problem(card, "unread", "records read x")`); `adhoc.recover(card, state="stopped")` returns 0; the stored name is `stopped` and no `unread` problem is left.
     - `test_recover_state_takes_only_the_read_name`: with the stored name set to `asking` by hand as above, `adhoc.recover(card, state="finished")` returns 1 and the stored name stays `asking`; `adhoc.recover(card, state="working")` returns 0, the stored name is `working` and no `differs` problem is left; `adhoc.recover(card, state="nonsense")` returns 1.
     - `test_cli_passes_state`: `cli` parsing `["recover", "t_x", "--state", "stopped"]` gives `args.state == "stopped"`, with `tests/test_cli.py`'s helper `parse(argv)` (:20).
     In `tests/state_known.py` add `DIFFERS_ARTIFICIAL = {}` with a comment (node id → why the test makes stored and read differ on purpose), and list in it the two tests that write the stored name by hand and keep it different until a flush: `tests/test_stored_state.py::test_status_shows_the_stored_state` and `tests/test_stored_state.py::test_recover_state_takes_only_the_read_name` ("the test sets the stored name by hand"). Run them: they fail (no `states.truth`, no `--state`).
  2. In `muster/states.py`, after `check`:
```python
def truth(card, got):
    """check()'s tuple with the stored name as the state for a run that has one: that row's actor, and stuck when the
    row's limit (limit(), on the read facts) has passed since the records last changed. got itself for a run with no
    stored name (no state, an old run's string, or unread). The read state stays the check (settle, sweep)."""
    state = stored(card)
    if got is None or state is None or state.get("name") is None:
        return got
    row_ = next(s for s in STATES if s["name"] == state["name"])
    most = limit(row_, got[3]) if got[3] else row_["limit"]
    if got[2] in ("orphan", "open-agent"):
        problem = got[2]
    else:
        problem = "stuck" if most is not None and got[4] >= most else None
    return state["name"], row_["actor"], problem, got[3], got[4]
```
     In `status.entry`, right after `got = states.check(card, board, now, requests, confirm=False)`, add `read_got, got = got, states.truth(card, got)`. Use `got` everywhere after, except the told lookup and its text: `states.key(card, read_got[0], read_got[2]) in states.told(card)` and `states.said(read_got[0], read_got[2], read_got[3], read_got[4])` with `shown` computed from `read_got`, because `states.sweep` tells a problem under the read name. Add to `test_status_shows_the_stored_state` nothing for this; `tests/test_status.py` covers the told lookup.
  3. In `adhoc.recover`, inside `with launcher.launch_lock(directory):` and right after `run = runs.load(card)`, before the stored-dict branch:
```python
        if state is not None:  # the human names the run's stored state: a legal name, the read one for a read run
            names = [s["name"] for s in states.STATES]
            now_ = states.stored(card)
            got = states.check(card, states.board(), time.time(), None, confirm=False)
            read = states.name(got[3], 0)[0] if got and got[3] else None
            if now_ is not None and now_.get("next") is not None:
                print(f"muster recover: {card}: a move to {now_['next']['to']} is cut off; run muster recover {card} "
                      "first, or archive the run")
                return 1
            if state not in names or now_ is None or now_.get("name") is not None and state != read:
                print(f"muster recover: {card}: --state {state} refused: stored "
                      f"{(now_ or {}).get('name')}, records read {read}; a read run takes only the read name")
                return 1
            states.write_state(card, name=state, since=time.time(), next=None)
            states.clear(card, "differs")
            states.clear(card, "unread")
            print(json.dumps({"card": card, "state": state}))
            return 0
```
     (import `json`, `time` and `states` where `adhoc` does not already). Wire `cli.py` and `intake.recover` as in Interfaces; `intake.recover_card` (a run with no run.json) ignores `--state`.
  4. In `tests/conftest.py` `state_problems`: add `differs = []  # (card, stored, read)` next to `bad_moves`. In `see(card)`, just before its last line `last[card] = now` (there `now` is the read name and not None), and only when `not runs.pending(card)` (a hook's event that waits leaves the records ahead, as `states.settle` skips it): `st = states.stored(card)`; when `st` is a dict with a name that is not None and `st["name"] != now`, append `(card, st["name"], now)`. At teardown, after the `bad_moves` checks: listed in `state_known.DIFFERS_ARTIFICIAL` and `differs` empty fails ("no longer differs: remove it from tests/state_known.py"); not listed and `differs` not empty fails with `f"{nodeid}: stored {s} but the records read {r}, card {c}: a step changed the records with no states.move; add the move in the step"`.
  5. Run `bash scripts/test-engine.sh` (the whole engine suite) once. For each test the new check fails, find the step that changed the records with no move and add the move there (PR #482 left gaps of this kind: a done or complete event at asking or revising leaves the stored state put, design Deviations T5). Fix the step, never the test. When a gap needs a pair that is not in `MOVES`, stop and report it (the human decides new rows). Each move you add or change is driven by a walk: it must already be in `test_state_walk.WALKED`.
- **Verify:** `bash scripts/test-engine.sh tests/test_stored_state.py tests/test_status.py tests/test_progress.py tests/test_states.py tests/test_state_walk.py tests/test_cli.py`

## Task 6
**The records say what changed, and the pipeline.json copy ends**

- **Exists because:** `states.py`'s docstring and the manual say the state is worked out and stored nowhere, and `pipeline.save` still writes `pipeline.json` as a copy for the old code; the next agent reads the text first, and a second copy is a second record to keep in step.
- **Model:** sonnet
- **Precondition (the build checks it before it dispatches this task):** the brief says to check `muster status --json` for problems on a live Sandboxed run before this copy goes. On 2026-12-10 none was live (see the header). A small Sandboxed run was started for this on 2026-12-10 (card `t_e8c251d6`, issue #460, at the human's word). Before dispatching, run `muster status --json` on this machine and read that run's row (`runs[]` with `card` `t_e8c251d6`): its `problems` list and its `problem`, and the top-level `problems`. Dispatch only when they are empty, or the coordinator (`hc send t22q`) says to go on; say in the PR body what you saw.
- **Files:** `muster/states.py` (module docstring; the comment above `MOVES` "The live check does not check moves: that needs a stored last state (issue #388)"), `muster/pipeline.py` (`save` ~:634, `copy` ~:640), `muster/adhoc.py` (`launch_run` ~:919, the `pipeline.copy` call), `muster/runs.py` (`fold` ~:105 and its call in `flush`), `tests/test_one_file.py`, `tests/test_crash_walk.py` (its table row "launch_run: run.json, then the pipeline.json copy", ~:19), `docs/muster/architecture.md` (~:34 and the "Where durable state lives" table ~:100-120), `docs/muster/reference.md` (~:234), `GLOSSARY.md`, `docs/decisions/2026-12-07-one-run-state.md`.
- **Interfaces:** none new. `states.read` and `states.check` keep reading the age of an old `pipeline.json` and the orphan check (a `pipeline.json` with no `run.json`, #380): those are files the old code left, still told to the human.
- **Steps:**
  1. Delete `pipeline.copy` and its call in `pipeline.save` (with the `ponytail:` comment) and in `adhoc.launch_run`. Delete `runs.fold` and its call at the top of the `flush` loop. Delete the tests in `tests/test_one_file.py` that test `fold` or the copy (keep any that test `pipeline_state` in run.json), and the crash walk's table row and kill point for the copy. Run `grep -rn "pipeline.json" engine/muster engine/tests` and fix each mention that says the file is written now.
  2. `muster/states.py` module docstring, replacing its sentences about where the state lives: "A run's state is stored in run.json's "state", and move() is its one writer. name() reads the state from the records each time; it is the check (settle, sweep), and a difference is a run problem." Replace the comment above `MOVES` with: "# (from, to, the rule: when the move is allowed and what is true after it). A move that is not here is illegal: move() refuses it and records a run problem. Each row has a walk in tests/test_state_walk.py."
  3. `docs/muster/architecture.md` ~:34: the run's steps record is `run.json`'s `"pipeline_state"`, and its state is `run.json`'s `"state"`, changed only by `states.move`; add that to the `runs/<card>/` row of the durable state table. `docs/muster/reference.md` ~:234: replace `pipeline.json` with `run.json` (`"pipeline_state"`: the task list, the current step, the sessions and the open request; `"state"`: the stored run state, with `"problems"`), and say `muster recover <card> --state <name>` names a run's stored state (a read run takes only the name its records read). Grep both files for `pipeline.json` and fix each.
  4. `GLOSSARY.md`: in its format (`**Term**:` on one line, the meaning on the next), near `**Run state**`: **Move**: "The one change of a Sandboxed run's stored state from one row of the move table to another, made by `states.move` with its effects." **Effect**: "One write a move makes outside the stored state, such as a request or the run card's status; each is checked (safe to run twice) or once." **Run problem**: "A row under `problems` in `muster status --json` that tells the human a run needs them: a refused or failing move, a lost effect, a stored state that differs from its records." Change the **Run state** line "worked out from its records by `engine/muster/states.py`" to "stored in run.json and changed only by a move; its records are the check". Use no word on an `_Avoid_` line.
  5. `docs/decisions/2026-12-07-one-run-state.md`: one line under its title: "The state is stored since `docs/decisions/2026-12-10-one-stored-run-state.md`."
- **Verify:** `bash hooks/glossary.test.sh && bash scripts/test-engine.sh tests/test_states.py tests/test_one_file.py tests/test_crash_walk.py tests/test_runs.py`

## Not in this plan

- The probes of a pull request closed, reopened or new on the same branch (#413's closed half, #441's closed half, #458, #225, #397) stay xfail with their issues: `MOVES` has no row for them, and they now give a run problem instead of nothing.
- The Activate card of a pull request merged outside muster: cleanup's resolve pass reads the merged head and opens it, as it does after an interrupted merge.
- Full access runs keep the read state (design, "Two paths for Full access").
