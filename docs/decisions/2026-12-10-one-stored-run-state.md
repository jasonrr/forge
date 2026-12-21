# One stored run state, one move, one id

> Superseded in part (2026-12-21): the effect-table row "Type into an agent's pane". An inbox send is the effect now, and an uncertain one stays uncertain. Nothing is typed into an agent's terminal now: `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md`.

Code paths are relative to `engine/` unless they start `herdr/`. Follows `docs/decisions/2026-12-07-one-run-state.md` (its STATES and MOVES tables in `muster/states.py` are kept as they are) and issue #388 with its comment of 2026-12-10. Revised after a review by the main Forge session.

## Problem

A Sandboxed run's state is worked out each time from five records (run card, `pipeline.json`, `run.json`, requests, release record) and stored nowhere. A step writes two or more of them in a row, with nothing to make them land together. `tests/test_crash_walk.py` kills muster between two writes in 11 places and finds 6 half-written faults: #380 (`pipeline.json` with no `run.json`), #391 four times (run card done, step not saved), #410 (a second open build card). #388's own limit was three. The blind spots of the 2026-12-07 design (pairs of states the records cannot tell apart) come from the same cause. A second cause: a run is named by things that can be used again. A branch keys a Full access card (#456), a pid stands for an agent (#469), a pull request link keys a Home row (#418), and a Home row key changes when the worktree goes (#447).

## Chosen approach

**The state is stored.** `run.json` gets `"state": {"name", "since", "count", "next"}`. `count` is the number of moves made. `pipeline.json` is folded into `run.json` under the key `"pipeline_state"` (`"pipeline"` is already a flag of `run.json`): `pipeline.save` and `pipeline.load` keep their names and use that key, so a run has one file and #380 cannot happen.

**One writer rule for run.json.** Every write of `run.json` holds the run's launch lock (`launcher.launch_lock`) and goes through `core.save_json` (temp file, then `os.replace`). Two writes do not hold the lock today and are changed: `adhoc.launch_run` saves `pipeline.json` and `run.json` before it takes the lock (:883, :891); it takes the lock first. (`track.py` :306 writes a Full access run's file, which has no stored state.)

**One move.** `states.move(card, to, args)` is the only code that changes `state`. Under the launch lock it:
1. refuses a move that is not in `MOVES`, and records a run problem (below);
2. saves, in one write, `"next": {"to", "args", "n": count + 1, "done": [], "tries": 0, "error": null}`. `args` holds every input the move's effects need (the answer text, the head sha, the request id, the note), so a replay never reads them again from records that may have moved;
3. runs the move's effects, in order, each from `args` and `n`;
4. saves `"name": to, "since": now, "count": n, "next": null`.

On each flush a run whose `next` is set runs step 3 again, then step 4. A request a move makes has an id of 16 hex characters, the first 16 of the sha256 of `<card>-m<n>` (the shape the inbox, Slack and Telegram accept), with `n` taken from `next`, so a replay finds the request the first try made (#410).
On each flush a run whose `next` is set runs step 3 again, then step 4. A request a move makes has the id `<card>-m<n>` (no `:`, which channel callbacks split on), with `n` taken from `next`, so a replay finds the request the first try made (#410).

**Every effect is one of two kinds,** declared where the effect is defined; a test fails on an effect with no kind.
- **Checked:** it reads first and acts only when its result is not there. Safe to run twice.
- **Once:** it cannot be read back, so its name is added to `next.done` (saved) before it runs, and a replay skips it. At most once: a crash between the save and the act loses it, and the run problem below tells the human.

| Effect | Kind | Why |
|---|---|---|
| Set the run card status | checked | sets a value |
| Make a request | checked | id from `<card>-m<n>` (`decisions.move_rid`); a second make finds the first |
| Make a request | checked | id `<card>-m<n>`; a second make finds the first |
| Answer, finish or make stale a request | checked | moves only from the status the move expects |
| Open a wait card | checked | claims a marker by exclusive create (`events.open_wait`) |
| Close a wait card, close sessions | checked | archive and close are set operations |
| Write the release record | checked | sets a value |
| Touch `activity/review` or `activity/revision` | checked | skipped when the file is newer than `next` was saved |
| Mark the pull request ready | checked | sets a value |
| Merge | checked | reads GitHub first (`decisions._merge` does now) |
| Open a pull request | checked | `pulls.of_branch` first |
| Post the comment that files unfixed findings, or any GitHub comment | checked | the body carries `<!-- muster:<card>-m<n> -->` and is posted only when no comment has it (#258) |
| Type into an agent's pane (a brief, an answer, a send-back) | once | a pane cannot be read back |
| Send a chat message or a notice card | once | the same |

The plan lists each effect of each row of `MOVES` against this table.

**Time limits.** Each outside call of an effect (`gh`, `hermes kanban`, the multiplexer) has a 60 s timeout, so a move holds the lock for at most its effects times 60 s. A hook event (`adhoc.deliver`, `events.move`) for a Sandboxed run calls `move`; when the lock is busy the event stays in the run's outbox and `runs.drain` tries it on each flush. An event still in the outbox after 10 minutes is a run problem.

**A move that keeps failing.** An effect that raises adds 1 to `next.tries` and saves its error. The flush goes on trying each minute (a gh outage ends by itself). From the 5th failed try the run has a run problem naming the move and the error. `tests/test_fail_forever_walk.py` (8 expected failures) is the measure: each failure that is a move of this design must turn into a run problem.

**Run problems.** A run problem is a row under `problems` in `muster status --json` and on the run in Home, plus a notice card where the board reaches someone. In standalone muster a notice card reaches nobody (#392), so the row in status is the one that must exist. Kinds: a refused move; a move that keeps failing; an outbox event older than 10 minutes; a stored state that differs from the records (below); a first read that fits no state.

**Changes no step made.** On each flush, for each run not at an end state, muster reads: the run card (a hand Archive is the move `any → gone`), and, when the run has a pull request or is past working, `pulls.of_branch` for its branch. Merged is `recommended → merged` (or `merging → merged`). A pull request closed, reopened, or a new one on the same branch (#413, #441, #458, #225) is a move when `MOVES` has it; when it does not, it is a run problem and the stored state stays. No move is invented here. `tests/test_github_walk.py` is the measure: an expected failure whose move is in `MOVES` must hold; the rest keep their issues.

**The derived state stays, as the check.** `states.name` (from the records) is no longer the truth. When stored and read differ on a live run, the stored state wins and the run goes on; the difference is a run problem with both names. The human can archive the run, or run `muster recover <card> --state <read name>`, which makes that the stored state when it is a legal row. Every test that drives a run (`conftest.py`, the three walks) asserts stored equals read after each step.

**The walk is made from MOVES.** A new test, in the same pull request as `move`, takes every row of `MOVES`, drives a run to its `from`, and kills muster after step 2 and after each effect. After one flush it asserts stored equals read, `next` is null, and there is no second open card or request. A move with no kill point fails the test. The 11 points of `test_crash_walk.py` stay; its 6 faults must hold.

**Runs that are live at the deploy.** The first read of a run with no `state` sets `name` from `states.name` and moves `pipeline.json` into `run.json`. When that read gives no single legal state, `name` is null and the run has a run problem; the flush makes no move on it until the human recovers or archives it. Going back to the old code is not possible after that read: the old code would read no `pipeline.json`. Release this with that known.

**Two paths for Full access.** Full access runs are out (the human's answer), so `progress` and `status` read the stored state for a Sandboxed run and keep the derived reading for a Full access run. The id changes below apply to both.

**Three pull requests** (the human's choice, 2026-12-10, after the main Forge session's review): 1, the one run id (below); 2, the stored state written and compared, readers unchanged, the crash walks at 0 faults; 3, the stored state becomes the truth, changes made outside muster are read, and the copy below ends, after pull request 2 has run on real runs. Until pull request 3, `pipeline.save` also writes the old `pipeline.json`, so the old code can be run again; this replaces the "no going back" paragraph above. A run that `adopt` cannot read keeps the old behaviour (its moves run their effects with nothing recorded) until the human names its state. A move stuck past 5 tries stops being tried until `muster recover <card>`; an archive or a stop drops a stuck move and records it. Three rows are added to `MOVES` (the human's yes): `finished > merged`, `finished-skipped > merged`, `revising > merged`, for a pull request merged outside muster (#413, #441, #393). A pull request closed outside muster stays a run problem until the human archives the run or reopens it.

**One id per run: the run card id, everywhere.**
- Engine: run folders, requests, notice cards and wait cards are keyed by the run card id. A Full access card is made once per worktree: its id is written to `<worktree git dir>/muster-card`, and `muster track` reads it from there. A new worktree on a reused branch has a new git dir, so a new card (#456). The branch is only shown.
- Home: a row of a run is keyed `run:<machine>:<card>` from the first time Home sees the run, worktree or not, so the key never changes (#447). A pull request of a run is matched to its row by the run card id, never by its link; a pull request with no run is keyed by GitHub's node id (`id` in `gh` JSON), which a repository rename does not change (#418).
- An agent process is not a run: it is named by its pid with its start time (`ps -o lstart= -p <pid>`, the same on macOS and Linux). `muster reply` refuses when either differs (#469).

## Cut and why

- A separate `state.json`: a second file is a second half-write.
- Removing `states.name`: without it nothing finds a step that forgot to call `move`.
- A stored state for Full access runs: their agent does the outside steps; no fault was found there.
- Fixing the six faults one by one with no stored state: it fixes the count, not the blind spots; #388 decided against it.
- Keeping `pipeline.json` for one release so the old code can come back: a second copy of state to keep in step.
- New moves or states, and the bold holes of the 2026-12-07 table: each keeps its own issue. A move this work finds missing goes to the human, as in that design.

## Open questions

None.

## Deviations
- T1 commit 1fc1746 (review fixes bafc334) — deviation: the launch outcome string `run.json["state"]` that `relaunch` and `ensure_sessions` saved is no longer saved, since `runs.patch` refuses `state` (old runs still hold the string; Task 2 meets a non-dict `state`); new `runs.save_steps` so only `runs.py` writes `run.json` (the static test needed it); new test helper `engine/tests/steps.py`; `track.end` takes the lock; review p3s fixed (fold skips same content and missing files, `pipeline.exists` needs a dict) — not fixed: none
- T2 commit 2405137 (review fixes 153473b) — deviation: `runs.save_key` added so only `runs.py` writes `run.json`; `flush` calls `adopt` in its own try; `problems` on every status row (Home contract needs the same keys); `DIFFERS_MOVES` starts empty (`DIFFERS` is empty); a once effect that raises keeps `inflight` and is reported `lost`; `recover` returns 1 when the retried move fails again; problem texts carry the move number; `recover --resend` sends every `lost` redo, and a raise midway can send an earlier one twice on the next resend (p3, accepted) — not fixed: none
- T3 commit c5b0b12 (review fixes df6b64f) — deviation: the crash walk and `conftest.py` look skip a run mid-move and check it after the flush (a move changes card and step, so a death between them is mid-move by design); five #391 entries removed from `state_known.py`; `file_unfixed` stays in `fix()` (it never ran in conclude); effects `end_request`, `ready_pr`, `open_pr`, `comment`, `file_findings`, `type_into` not written (no move here uses them); a failing effect counts as a try instead of raising out of `advance`; `pipeline.move` patches every key the step changed; `conflicts.end` (`working > gone`) left to Task 4 — not fixed: none
- T4 commit 99f5dc1 (review fixes c8ca0df) — deviation: release moves follow the release record instead of being its effects (one record holds many runs); a write whose run is not at the expected stored state goes on outside a move (PR 2 must not block work); the review card is posted outside the move; `_design_done` unchanged; `pipeline.build_merge` recovers a request cut off after GitHub merged; a busy tap fails the request and opens a fresh card (as a refused tap does); three moves the code makes are in neither `MOVES` nor `DIFFERS` (`merging > finished`, `finished > revising`, `deciding-merge > revising`) and are left to the human; `inbox.stale` and the queued merge (#383) not converted — not fixed: none
- T5 commit 53cb8c4 (review fixes 04647b8) — deviation: `timeout=300` added to about 30 test fakes of `core.run`/`core.kanban`; the outbox problem is posted for a failing entry over 600 s old and cleared when the queue empties; effects run without a move when the stored state is not the expected one (Task 4's pattern), so a done or complete event at `asking` or `revising` leaves the stored state put (a gap for PR 3); `events.moved` keeps the entry when its wait card did not open; the worktree folder was deleted mid-task (not by the build) and recreated at the same path from the branch — not fixed: none
- T4 follow-up commit 5f0e346 — deviation: the human chose to file one issue (#488) for the three moves in neither table and allow them; `DIFFERS_MOVES` lists them keyed to 488 and the code makes them through `move`; the Merge tap stopped by its refusal check is `merging > finished` again (no fresh card, as before this PR), not the hand-back of c8ca0df; at yolo, `build_finish` leaves out the review touch on `deciding-merge > revising`; one passing mix inside the build step is listed in `state_known.KNOWN` under 488 — not fixed: #488
- T6 commit 8d599d2 (review fix d3940c1) — deviation: the walk found five pairs failing; fixed in the code: `launch_run` moves to `working` only once `launched` is saved (`advance` finishes a cut-off move in its not-launched branch), and the merge is a checked effect `merge_request` of the move to `merging` (raises while GitHub cannot be read); the human chose strict xfail keyed to #480 for `any > gone` by hand archive and `working > working` (one write, no half-write), and #480 names both; one parametrize over (pair, k); `test_zz` needs the whole file to run (p3); a launch whose first session never saves `launched` stays stored `launching`, as the records read it (p3) — not fixed: none
- review commits c4219d5..f777c42 — deviation: move-made request ids are the first 16 hex of sha256 of `<card>-m<n>` (the coordinator's choice), so the channel checks stay as they were; new `states.settle` in the flush finishes cut-off moves for every run, moves a run stored launching with `launched` saved to working, and tells a `differs` problem only when it lasts 120 s with no outbox entry waiting; the 60 s limit on effects is a contextvar `core.limited` around every effect, not a keyword on each helper; the release pass skips illegal moves without a problem; `cleanup.retired` raises when the archive move fails — not fixed: https://github.com/jasonrr/forge/issues/490
- T1 commit 225133e — deviation: `hooked` keeps a saved start time when `ps` fails for the same pid and drops it only when the pid changes; `start_time` also catches OSError (review p2s); `tests/test_runs.py`'s fake `core.run` takes `timeout=` and lets `ps` through — not fixed: none
- T2 commit 50074d0 — deviation: a shared `samePr` (card, then node id, then url) also does the `homeGroups` match of a run to its merged pull request, so the rename fix reaches the run's row (review p2) — not fixed: none
- review commit 80fabbe — deviation: `start_time` pins LC_ALL=C and TZ=UTC0; `tracks()` keeps a run on its worktree by PR number; the merged-list merge carries the run's card (`withRanCards`) — not fixed: https://github.com/jasonrr/forge/issues/483 https://github.com/jasonrr/forge/issues/484 https://github.com/jasonrr/forge/issues/485 https://github.com/jasonrr/forge/issues/486
- review commits 00084a1 e56774c 9fd7acc 91cc3d0 — deviation: sent back by Jason; fixed #483 (one `runPr` match: card, node id, url, PR number only in a known same repository), #484 (`track.make` takes a held Full access card only with the same git-dir nonce, saved in run.json; a Sandboxed launch ends every gone-worktree Full access holder), #485 (a run row key carries the clone root, looked up by run.clone first), #486 (`samePr`: same card, else node id, else url); the plan's "leave branch_holder" was withdrawn for #484 — not fixed: none
- review commit 20a845c — deviation: merged origin/main (conflicts in `adhoc.launch_run`, `track.make`, `tests/test_runs.py`, each kept both sides); the move walk's every-move check now reads the tables instead of the other cases' outcomes, because CI runs them on other pytest-xdist workers — not fixed: none
- PR3 T1 commit e663c2b — deviation: none — not fixed: none
- PR3 T2 commit 07cfbf6 — deviation: walks run the PR #482 tests through lazy imports; the deciding-merge row reads build sent-back too — not fixed: none
- PR3 T3 commit 6b2dd33 — deviation: none — not fixed: none
- PR3 T4 commit 14e5618 — deviation: tests/test_outside.py drops the unused time import; a pull request closed outside muster also leaves a differs problem (inbox.stale ends its build request with no move), left to T5 — not fixed: none
- PR3 T5 commits 8b62cf2 2cbc5b2, fix round c8aa6fb..b2fb060 — deviation: adhoc.stalled now moves revising > asking (a step with no move, found by the conftest compare); DIFFERS_ARTIFICIAL lists hand-written fixtures; the human chose "closed: A" (inbox.stale keeps a closed PR's build card open, problem text says reopen or archive); the merge the run's own agent chose is fixed in build_fact (executing once its merge request exists), not in STATES; truth, settle and outside take an unknown stored name — not fixed: none
- PR3 T6 commit ab48eca — deviation: the pipeline.json copy and runs.fold are gone (checked first: the live run t_e8c251d6 stored asking, read asking, no problems, 2026-12-11 03:15 UTC); the old-file orphan check stays; the crash walk's copy kill point is removed — not fixed: none
- PR3 review commit 36bde7c — deviation: the "closed: A" rule moved into decisions.obsolete (gateway and inbox both call it); outside clears the closed problem on merged, checks a newer PR first, archives before the stuck-move check, and re-reads the stored state under the lock after GitHub; release.tapped counts only an unconfirmed merge — not fixed: https://github.com/jasonrr/forge/issues/492 https://github.com/jasonrr/forge/issues/493 https://github.com/jasonrr/forge/issues/494
- PR3 #492 commit a4514d1 — deviation: the human chose a new row merging > finished-skipped; decisions.not_merged picks it for a run whose human skipped work, with its walk test_merging_to_finished_skipped — not fixed: none
