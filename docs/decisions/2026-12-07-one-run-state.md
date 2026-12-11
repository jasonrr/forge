# One run state for a Sandboxed run

The state is stored since `docs/decisions/2026-12-10-one-stored-run-state.md`.

Code paths are relative to `engine/`.

## Problem

A Sandboxed run (a run whose `run.json` has a `pipeline` or a `role`) has no single state. Its state is the mix of five records, and nothing says which mixes are legal:

| Record | Where | Values |
|---|---|---|
| Run card status | the board (`cards.status`) | ready, blocked, done, archived |
| Pipeline step | `runs/<card>/pipeline.json` | the steps and stop codes of `pipeline.py` |
| Request status | `decisions/<id>.json` | open, answered, executing, done, failed, stale |
| Release change state | `release/<repo>.json` | merged, asked, held, deploying, live, released, not-live, rolled-back, never, closed |
| Pull request | GitHub | open or draft or merged or closed, its head, its merge state |

One job (`runs.flush`) moves all five. Of 59 groups of past edge cases (about 130 issues), 14 were a record left half-written, 11 a step with no rule for when it may run, 9 two records that disagreed, 7 a run that waited for ever. Each was a mix no step expected. A Full access run hides this: its agent does the outside steps itself and never runs muster's verify, publish or stage. `progress.state` gives a run one status text, but it takes the first match from file times and can never say "this mix is wrong".

## Chosen approach

A table of run states, and one check that reads it. The table says what **should** be legal, not what the code does today. The state is worked out from the records each time and stored nowhere. No step changes. One small file is new: `runs/<card>/state-told` lists the problems already told for that run, because a notice card the human archives is not found again by its key, and without the file the same problem would post a new card every minute.

### The table (the human approved each row)

Run kinds: **P** a plan, design or bug run (a pipeline run); **R** a role run (`--role`, no pipeline, so no step and no verdict); **C** a conflict run (`run.json` has `lands`; its one step is `land`); **D** a debugger run after Not live (`run.json` has `deploy`). "Live session" means the multiplexer reports the run's agent as working.

| State | Kinds | Run card | `run.json`, pipeline step | Requests and cards beside the run | Release change | Who acts next | May stay unchanged |
|---|---|---|---|---|---|---|---|
| launching | all | ready | no `launched`; step is the first step | none | none | engine | 10 min |
| launch-failed | all | blocked, kind capability | no `launched` | none | none | the human (`recover`, or archive) | no limit |
| working | all | ready | `launched`; step is debug, root-cause, plan, plan-review, coder, review, branch-review, branch-fix, branch-rereview or conclude (C: land); no `request`, no `decision` | none open | none | a role's session, or the engine between sessions | 15 min with no live session |
| asking | all | ready | step as in working; `request` set (P, C, D) | exactly one open held question (header Pipeline or Root cause) and one blocked wait card. R: the wait card alone. Also (P, R): a role that revises after a send back and ends blocked: the run card stays done, step finished, a feedback request done, no build request open, and a wait card asks the human | none | the human, or the run's own agent when the mode is auto or yolo | no limit for the human; 10 min for the run's own agent |
| stopped | P, C, D | blocked, needs_input | step stopped | none open | none | nobody | end state |
| recorded | P, D | done | step `left` (the code's name), answer Record it; no pull request | Root cause question done; **the root cause is on the run's issue, or on a new issue when it had none** | none | nobody | end state |
| dismissed | P, D | done | step `left` (the code's name), answer Dismiss it; no pull request | Root cause question done; nothing is recorded outside the run's folder | none | nobody | end state |
| deciding-merge | P at yolo | ready | step `build` (the code's name) | none until the run's own agent chooses | none | the run's own agent | 10 min. 60 min while a merge it chose waits for GitHub's checks (`release.WAIT_MAX`) |
| finished | P, R | done | step finished; `verdict` set (R: none); `closed` | a ready pull request at `verdict.head`; `activity/review`; no open build request | none | the coordinator. Nobody, when a done build request says Leave open, or when there is no pull request to review (a role run that ends in a report; a pull request merged by hand that cleanup resolved) | 60 min. No limit when nobody has a review to do |
| finished-skipped | P | blocked, needs_input | step finished | a draft pull request; no open build request | none | the human | no limit |
| recommended | P, R | done | step finished | exactly one build request, open (or `answered` by the merge rule, waiting), whose head is the pull request's head | none | the human, or the merge rule | no limit for the human; twice `WAIT_MAX` for a request the rule answered and still waits on |
| revising | P, R | done | step finished | a feedback request done with a sent outcome; `activity/revision` newer than `activity/review`; no open build request; no wait card (a blocked role reads asking) | none | the role's session | 15 min with no live session |
| merging | P, R | done (at yolo from deciding-merge: ready) | step finished (or build) | one build request `executing` | none | engine | 10 min |
| merged | P, R | done | step finished | build request done, outcome Merged; an Activate card may sit beside the run and is not part of the state | none (the repo names no deploy branch), or merged, asked or held | the human through the Release request; the cleanup pass when there is no deploy branch | no limit |
| releasing | P, R | done | step finished | Release question done | deploying | engine | twice `DEPLOY_WAIT` (the release pass has its own limit first) |
| live | P, R | done | step finished | none open | live, or released (no live check) | the cleanup pass | cleanup's own limits |
| not-live | P, R | done | step finished | an open Not live question, or a D run that is not at an end state | not-live | the human, or the D run | no limit |
| gone | all | archived | `retired` with `archived`; worktree removed | none open; no live session | any | nobody | end state |

### The moves (each row's exits, and the rule for each)

| From | To | Rule: when it is allowed, and what is true after |
|---|---|---|
| launching | working | The brief reached the agent. After: `launched` is saved. |
| launching | launch-failed | The launch raised. After: the run card is blocked, kind capability. |
| launch-failed | working | The human ran `recover`. After: the session started, `launched` is saved, and the run card is unblocked. The run is never seen in launching again. |
| working | working | The step's own check passed (the plan parses; Verify passes inside the wall; findings were read). After: the next step's sessions are recorded before they start. |
| working | asking | A stop with its code, a blocked note, or (R) an idle agent. After: the question, `request` and the wait card all exist. |
| working | finished | The last step passed, the pull request is ready and read back, the run card is done. After: `verdict.head` is the pull request's head. |
| working | finished-skipped | As finished, but a task or review was skipped. After: the pull request is a draft and the run card is blocked. |
| working | deciding-merge | The mode is yolo and the verdict is clean. |
| working | gone | C only: the conflict run pushed its merge, or the pull request moved on. |
| asking | working | The answer is Retry, Skip or the human's own words. After: the request is done, the wait card is archived, `request`, `why`, `code` and `decision` are cleared. |
| asking | stopped | The answer is Stop. After: sessions are closed. |
| launching, working, deciding-merge | stopped | **The human stops the run at any time (a Stop control in Home, `muster stop <card>`).** After, as for the Stop answer: sessions are closed, the run card is blocked, a pull request stays a draft, the work so far is kept. |
| asking | recorded | Root cause question, answer **Record it**. After: the root cause and the way to see the failure are a comment on the run's issue, or a new issue. |
| asking | dismissed | Root cause question, answer **Dismiss it**. After: nothing is built and nothing is recorded. |
| deciding-merge | merging | The run's own agent chose to merge. |
| deciding-merge | finished | The run's own agent gave the choice to the human. After: the run card is done. |
| finished | recommended | `recommend` passed its refusal checks: the pull request is open, not a draft, at the reviewed head. |
| finished-skipped | recommended | The same, and the human asked for it. |
| recommended | merging | A Merge tap, or the merge rule. The refusal checks run again; GitHub says the pull request can merge. |
| recommended | revising | A Send back tap. After: the feedback reached the agent (`activity/revision`). |
| recommended | finished | The pull request's head moved from outside, or the human answered Leave open. After: the old request is stale and, for a moved head, **a new review card exists**. |
| revising | finished | The worktree's head differs from the reviewed head and Verify passes. After: a review card for the new head. |
| revising | finished | The agent was nudged once and stopped again with no new commit, at the head sent back: it judged nothing needs to change. After: a review card for that same head, and no revision is due. Added 2026-12-08 with the human's yes. |
| revising | asking | The role ended its turn with a blocked note. After: the run card stays done and a wait card asks the human (the asking row's third mix). |
| asking | revising | The human answered a role that asked during a revision, and the agent goes on with the revision. After: the note's wait card is closed. |
| merging | merged | GitHub says merged, read back. After: the request is done; the Activate card exists when the change needs activation. |
| merging | recommended | GitHub refused, or its answer could not be read. After: **a new open build request exists**, for a human tap as for the rule. |
| merged | releasing | Release now. **The commit's CI run passed**; the move is a fast-forward. |
| merged | gone | No deploy branch: the cleanup pass, after its quiet time. |
| releasing | live | The deploy run ended and the live check passed (or there is none). |
| releasing | not-live | The deploy run failed, or the live check failed three times over five minutes. |
| not-live | merged | A roll back deployed. After: the change is rolled-back and waits to be released again. |
| not-live | live | A fix from another run deployed, and the live check passed. |
| not-live | gone | The human answered Leave it, and the cleanup pass ran. |
| live, recorded, dismissed, stopped, finished, finished-skipped | gone | The cleanup pass's own rules. |
| any | gone | The human archived the run card by hand, or answered Stop the run to a blocked coder's question. A live session after that is a problem. |

Any move not in this table is illegal. "By hand" means a change to a run card's status that no step of muster made: Home's Archive button, a `card` command typed in a shell, or the Hermes board. Archive by hand is legal from any state (the last row). Complete or block by hand is illegal while the run is launching, working, asking or deciding-merge: the control for that is Stop. The rules in bold are not true in the code today; they are known holes. One of them is the Root cause question: the code offers Fix it and Leave it, and Leave it does not say whether the human means "later" or "never". The table has the three ends a debug run should have: fix it, record it, dismiss it. The Not live question gets the same two answers in place of its Leave it. Until that issue is fixed, the code's one step `left` reads as dismissed. Another is Stop: the code can stop a run only as the answer to a question it asked (`pipeline.halt`), so a human who wants to stop a working run has only the `card` commands, which freeze it.

**Every difference gets an issue.** Wherever these tables differ from the code as it is (a rule the code does not keep, a mix the code can reach that no row fits, a state name that means something else in the code, such as the step `build` for deciding-merge), one issue is filed when this design is approved, and the `KNOWN` dict in the tests names it. An agent will read the code without the table, so the code must also point back. At each place where the code differs, the build adds a comment on that line: the state or move it differs from, `muster/states.py`, and the issue number (for example, at the step `build`: `# run state: deciding-merge (muster/states.py); the names differ, issue #N`). The fix for an issue removes its comment. `pipeline.py`'s list of steps gets a comment naming `states.py`, and a test fails when a pipeline step, a request status or a release change state exists in the code and in no row of `STATES`.

**Two rules for every move.** A step saves its record after it acts, or a replay of the step is safe. A run that is not at an end state always has exactly one "who acts next".

**Blind spots.** The records cannot tell these apart today, so each pair reads as its first state. This change adds no record to fix them; they are the list for the stored state (below). merging and "GitHub merged it, unrecorded"; finished and "merged by hand, no deploy branch, no chat record" (one false stuck notice is possible, issue #393); recommended and "merged by hand on GitHub"; merged with no deploy branch and gone before `retired` is saved; launching and a launch-failed whose block failed (the 10 min limit catches it); asking and an old wait card left after the answer; working and an idle revising; `asked` and `merged` in the public view.

### The issues (filed when the human approved this design)

The build puts each number in the `KNOWN` dict where a test needs it, and in the comment on the line where the code differs.

| Issue | Difference |
|---|---|
| #375 | The state deciding-merge is the step `build` in the code |
| #376 | "finished" means three things: the step, this table's state, and `progress.state`'s key for a merged run |
| #377 | A build request made stale by an outside push leaves no new review card |
| #378 | A refused or unconfirmed Merge tap leaves no open build request |
| #379 | Release now checks that a CI run exists, not that it passed |
| #380 | A launch crash leaves `pipeline.json` with no `run.json` |
| #381 | A run card archived or completed by hand mid-run freezes the run with sessions open |
| #382 | A `gh` failure in tick, accept plan or conclude retries every flush with no limit and no notice |
| #383 | Merge queued closes the request and nothing watches the pull request |
| #384 | Send back to a gone agent fails and reopens for ever |
| #385 | Root cause and Not live: Record it and Dismiss it in place of Leave it (states recorded, dismissed; the code's step `left`) |
| #386 | A working run cannot be stopped: `muster stop` and a Stop control in Home |
| #387 | The check for conflict runs and debugger runs (phase 2) |
| #388 | Deferred: one stored state field and one `move()` |
| #389 | Deferred: stop a run on an illegal mix |
| #391 | A crash between completing the run card and saving the step leaves card done with step build for one flush (found by the build's tests) |
| #395 | The cleanup pass never retires a run whose card stays blocked (stopped, finished-skipped to gone; found by the walk) |
| #396 | The cleanup pass retires a not-live run with no answer (not-live to gone; found by the walk) |
| #397 | A run that asked during a revision still reads asking after its pull request ended, and nothing asks the human (found by the walk) |
| #398 | `muster recommend` is accepted while a revision is due: revising or asking to recommended, no move of the table (found by the walk) |

Two differences get no issue because this change ends them: a run that never records `launched`, and a finished run that no coordinator reviews, both waited with no notice. The check's `stuck` problem now tells the human.

### The check

New module `muster/states.py`. `STATES` and `MOVES` hold the two tables above and are their only copy: the manual (`docs/muster/reference.md`) gets one line that points to the module. `states.read(card)` gathers the records from muster's own files and the board. It makes no call to GitHub: for the pull request it uses what muster already saved (`pipeline.json` `pr` and `verdict.head`, `activity/review`, the request's `pr` and `head`). `states.name(records, now)` is pure and returns `(state, who acts next, problem)`. `problem` is `None`, or `illegal: <which records disagree, with their values>`, or `stuck: <state> for <n> min with nobody to act`. No row matching is `illegal`.

`runs.flush` calls the check after a run's own work, including for a `closed` run. On a problem it posts one notice card with `cards.post(cards.TELL, card, key=f"state:{card}:{problem code}", ...)`: the key makes it once for each kind of problem of each run. There is no quiet list: the count of notice cards says which hole to fix first. Status shows a problem only when it holds now and the check already told it, so status and the notice cards agree and status reads no multiplexer. For the same reason status never shows "stuck" for a state a role's session holds (working, revising): only the sweep can ask whether an agent works. muster repairs nothing and stops nothing. A failure of the check itself is logged and never stops the flush. The live check does not check moves: that needs a stored last state.

`status.entry` gains `run_state` and `problem`, and appends the problem to `text` (as it does for a late flush), so both Homes show it with no change to Home. `state` (the `progress.state` key: what the agent is doing now) stays. Update the fixtures in `tests/contract/status/`. Add the state names to `GLOSSARY.md` under one heading, one meaning each. The notice card, with real data:

    forge · feat/one-run-state: the run's records disagree
    No run state fits. Run card: ready. Pipeline step: finished.
    Nothing will move this run. Worktree: /Users/…/worktrees/one-run-state

### Build order

Phase 1: the two tables, `read`, `name`, the flush call, the status fields and the tests, for kinds P and R. Phase 2, a later pull request: the check for kinds C and D. Their rows are in the table now, and in phase 1 the check returns no problem for a run with `lands` or `deploy`. The human chose to build in a conversation with full access (/forge:plan, then /forge:build), not in a Sandboxed run.

### Tests

New `tests/test_states.py`: (1) one fixture for each row and kind gives that row's name; (2) no mix of records matches two rows; (3) every row that is not an end state names who acts next; (4) every move in `MOVES` starts and ends at a row of `STATES`, and every row that is not an end state has a move out; (5) each mix below gives a problem: step coder with the run card archived and a live session; step coder with the run card done; step conclude with the run card done; `pipeline.json` with no `run.json`. (Not built: "step finished with an open Pipeline question". A finished run can lawfully have an open wait card, and the records cannot tell the two apart; it joins the blind spots.) Also: wherever an existing pipeline, decisions or release test ends a flush, assert that `states.name` gives no `illegal`. A mix that is illegal today because of a known hole goes in a `KNOWN` dict in the test, keyed by its issue number, so the suite passes and each later fix removes one entry.

Followed: `2026-12-04-notice-cards.md` (cards go through `cards.post`), `2026-12-03-pipeline-stop-codes.md` (read the `code`, never the sentence), `2026-12-02-blocked-revision-state.md`, `2026-12-01-no-waits.md` (the check asks nothing; it tells), `2026-11-21-standalone-muster.md` (both backends, through `core.kanban`).

## Cut and why

- **One stored state field and a `move()` that every step must use.** The human expects this to be needed. Cut from this change only: it touches about 40 writes, and the tables here are what it needs first. GitHub and the board are outside muster, so the check stays needed either way. Decided: two weeks after the check is in use, count the notice cards; three or more of the kind "a step left a record half-written" means the stored state is the next design. Issue #388.
- **Stopping a run on a problem.** A wrong row would freeze a good run. Decided: after two weeks with no false alarm, add it. Issue #389.
- **Fresh GitHub reads in the check.** A call for each run each minute. Without it the check cannot see "merged on GitHub, open in muster" (#336, #150).
- **Repair.** A wrong repair hides the defect.
- **Fixing the holes.** Each one confirmed in code becomes an issue; each fix removes a `KNOWN` entry.
- **Activation as a run state.** No record says "activated". The Activate card stays a card beside the run.
- **Full access runs, issue runs and held issues (`hold.py`).** They have no pipeline records.
- **Replacing `progress.state`.** It words the status message and is not wrong.
- **The 100x property checker.** It is JavaScript and runs JavaScript functions. pytest over the tables gives the same checks here.

## Open questions

None.

## Deviations
- T1 commit 8d8cff2 — deviation: none — not fixed: none
- T2 commit d4f32d6 — deviation: the build fact is its own function build_fact with a BUILD map; an unknown request status passes through as itself (review p3) — not fixed: none
- T3 commit e87149f — deviation: three fix rounds: an open agent that was told is not read again; told() survives an unreadable file; the board read is its own function board(), and conftest reads the tests' fake board through a shim (tests.test_outside_push alone skips the sweep: it counts board calls) — not fixed: none
- T4 commit 8c1af48 — deviation: status cannot see an orphan (no run record) or an open agent (it reads no multiplexer), so it words only illegal and stuck; one existing assertion on key order moved from [-1] to [-3] — not fixed: none
- T5 commit 64434e2 — deviation: grew on purpose: the fixture also looks at the run after every pipeline.advance and adhoc.reconcile in every test (1,264 looks; 1,261 fit one state); KNOWN holds two tests, each with the facts it is listed for (#381, and #391 which the build found and filed); ARTIFICIAL is empty; one test is in NO_LOOK and one module in NO_SWEEP because they count board calls — not fixed: https://github.com/jasonrr/forge/issues/391
- T6 commit 5832ef0 — deviation: one comment more than the plan listed: issue #391 at the crash-repair branch of pipeline.advance — not fixed: none
- review commit acfcbfe — deviation: the code table gained what the design's table already had and the plan's code lacked (four moves to gone; a limit for releasing and for a request the merge rule answered, each twice the engine's own wait); a ninth fact, review (due or none), so a finished run with nothing to review has no limit; status shows stuck only when the next actor is not a role's session; the board is read without comments; a test reads release.py for change states; the glossary gives each state a meaning — not fixed: https://github.com/jasonrr/forge/issues/392
- review commit a1071ae — deviation: a run's age also counts its repo's release record, so a group release does not read as stuck — not fixed: https://github.com/jasonrr/forge/issues/393
- walk commits a6e1b50, 1c25071, a08f05a — deviation: a walk script (engine/tests/test_state_walk.py) drives a real run through every move, and every test checks each move it makes; it showed three moves of the approved table the code never makes, and the human approved the changes on 2026-12-07 (launch-failed > working; revising > asking through a third asking mix; not-live > merged and not-live > live in place of not-live > releasing); build_fact reads an executing merge first — not fixed: https://github.com/jasonrr/forge/issues/395 https://github.com/jasonrr/forge/issues/396
- walk commit f75e910 — deviation: the move asking > revising, approved by the human on 2026-12-07 after the second review of the walk found it missing; the move check also looks after an answer reaches an agent — not fixed: none
- walk commit ce325e4 — deviation: none in the table; recommend during a revision is a difference with an issue, by the human's ruling on 2026-12-07 — not fixed: https://github.com/jasonrr/forge/issues/398 https://github.com/jasonrr/forge/issues/397
