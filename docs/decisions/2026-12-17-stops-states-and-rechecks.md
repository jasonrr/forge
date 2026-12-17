# One table for stops, one name for each state, one rule for what blocks (#728)

Code paths are relative to `engine/`. Line numbers are of main at 5584b29d. Covers #375, #376, #385, #387, #389, #411, #263, #265, #432. Each item was checked against that commit on 2026-12-17: every one is still true, except #265's "pings twice", which cannot happen since the cards went (`2026-12-12-one-run-record-no-cards.md`).

Followed: `2026-12-07-one-run-state.md` and `2026-12-10-one-stored-run-state.md` (STATES, MOVES, `states.move` and its checked effects stay), `2026-12-03-pipeline-stop-codes.md` and `2026-12-13-facts-in-fields.md` (code reads a field, never a sentence), `2026-12-16-stop-run.md` (Stop is `stopping.request`), `2026-11-30-fewer-stops.md` (three rounds stay), and the learning that a state table ships with a walk.

## Problem

The nine issues are three faults, each a thing said in more than one place.

1. **A stop's words and its action are chosen apart.** `pipeline.stop` takes a sentence, an optional code and `unpushed`. What Retry and Skip then do is if/else on the step name in `retry` (:2320) and `skip` (:2260). The option texts (`SKIP_SAYS`, `RETRY_SAYS`) are fixed strings picked by step. So they disagree: all seven items of #263, and six more found in this check (Skip at a branch step shows the task text; Skip after a failed plan publish does what Retry should and marks the review skipped; Retry at conclude or land says "fresh agent" where no agent does the work; two stops after a push say Skip leaves a draft when the pull request is ready). 11 of the 35 stops pass no code.
2. **A state has a second name.** The step `build` is the state deciding-merge (#375). `finished` is a step, a state and the `progress.state` key of a merged run (#376). The step `left` and the answer Leave it are the states recorded and dismissed (#385). The check skips conflict and debugger runs (#387), and the walk calls `release.ended` in place of the answer path (#411), so nothing tests the names for those kinds. The notice for a run whose records do not fit says "Nothing will move this run", and `pipeline.advance` moves it (#389).
3. **What blocks a review is written in four places.** `blocking()` (p1, p2) for plan and task reviews, p1 for the branch review, nothing for the branch re-review, p1 at the task round limit. The plan and task recheck briefs let a recheck open "anything the revision itself breaks, at its own severity", so each round can open a new p2 (#432: three rounds, 40 minutes, a five-task fix).

## Chosen approach

A rewrite of the three places, in three pull requests, in this order. Each choice below that the human was not asked about is marked **Choice**.

### 1. `STOPS`: one table, keyed by stop code (pull request 1; #263)

`stop(run, state, code, detail="")`. `code` is required and is a key of `STOPS`; a test fails on a call with a code not in the table. `unpushed` and the sentence argument go. A row holds: the words for what happened (with `detail`), whether muster retries once first, the **retry action** and the **skip action** (or none). An action is a function with its own option text beside it, so the text shown is the text of the function that will run. `retry`, `skip`, `SKIP_SAYS`, `RETRY_SAYS`, `RETRIED`, `what_stopped`'s if/elif and `lands.can_skip`'s delete become lookups in this table. `orchestrator.CLASSES` reads its class from the row.

Actions (the whole list). Retry: `fresh` (the step again, a new agent), `round` (one more fix round, a new agent), `again` (the step runs again with the work that is there; no new agent: a failed publish, a failed plan publish, the conclude step, a conflict run's push). Skip: `skip-task`, `skip-branch`, `use-plan`, `finish-as-is`, `end`. A row names an action only where it differs from the step's own; one resolver, `actions(run, state)`, gives both the option text and the action. A typed hint gets a fresh agent wherever the step has one.

Conclude gets a code for each fact, in place of `publish`, `unfinished` and a sentence:

| Code | When | Retry | Skip |
|---|---|---|---|
| `push-refused` | the push failed | `again` | `finish-as-is` |
| `unseen` | the plan or design has an edit with no commit | `again` | `finish-as-is` |
| `pushed-unrecorded` | the push worked, then `gh` failed (#263 c) | `again` | `finish-as-is` |
| `conclude-refused` | the pull request was closed or merged by hand, or the worktree's git files changed | `again` | `finish-as-is` |
| `pr-wrong` | the read back gave an answer that cannot change: two open pull requests, a wrong base, uncommitted files (#263 f); or it stayed a draft or behind for five flushes | `again` | `finish-as-is` |

A read back that only does not show the push or the ready mark yet is not a stop (#263 d): it is read again on each flush through `states.due`/`states.failed`, and asked about as `pr-wrong` after five flushes. A GitHub that cannot be asked waits with the back-off `gh ready` already has. `adhoc.verified` returns a code with its sentence. `finish-as-is` reads the pull request and says "is a draft" or "is ready" from that read (#263 a); it never says a review was skipped when it ran. The state is finished-skipped, whose meaning widens to "work skipped, or the last step not finished". **Choice:** `pr-wrong` may be answered by the run's own agent at auto and yolo, as `unfinished` could; the other four are the human's alone, as a stop with `unpushed` was. **Choice:** a run stopped by the old code (a `code` not in `STOPS`, or `unpushed` set, #263 g) gets the step's own actions; no words of the old record are printed. **Choice:** a stop on a refused stage or guard (`refused`) keeps a fresh agent on Retry, because the agent often caused it.

**The walk.** `tests/test_stop_walk.py` takes every row of `STOPS` and every answer it offers, drives a real run to that stop, answers, and asserts the action that ran is the one whose text was shown, and that a row with no agent action started no session.

### 2. One name for each state (pull request 2; #375, #376, #385, #387, #411, #389)

- **Steps name work only.** The step `build` becomes `deciding-merge` (the state's word; it is that state). The steps `finished` and `left` go: a run whose work is over has `step: null`, and the stored state says which end it is. The request kind `build` and the orchestrator ask `build` keep their word. `progress.state`'s key for a merged run becomes `merged`; Home's loader reads an old engine's `finished` as `merged` for a run with no stored state. A carry renames the step in live runs on first read.
- **Record it and Dismiss it.** The Root cause question offers Fix it, Record it, Dismiss it (and Roll back for a failed release). The Not live question offers Roll back, Record it, Dismiss it. Record it posts the root cause and the way to see the failure (for Not live: the change, the failed check and its output) as a comment on the run's issue, or opens an issue when it has none, with `publish.issue_comment` / `publish.open_issue` as a checked effect of the move, then ends as `recorded`. Dismiss it ends as `dismissed` and posts nothing. `recorded` gets its facts in `STATES` (`unbuilt=385` goes). At yolo the run's own agent may answer Fix it or Record it, never Dismiss it and never Roll back (`orchestrator.py:13`): the human chose this on 2026-12-17. **Choice:** typed "stop" or "skip" is Dismiss it, as Leave it was. **Choice:** a Not live request that ends with no tap (the run was archived, a newer release took its place) has the outcome "Ended with no answer", not the human's Leave it. **Choice:** `move()` no longer lets a stop settle from recorded or dismissed (no row of `MOVES` has it).
- **Conflict and debugger runs are checked.** The `kind in ("C", "D")` skip goes from `states.check`, `quiet` and `conftest.py`. One fixture for each of their rows; walks for each of their moves, with `working > gone` out of `NOT_WALKED`. The two not-live walks answer through `release.settle_failed` and `pipeline.act`.
- **A run whose records do not fit is held** (#389; the human chose the hold on 2026-12-17). While a run has an open `differs` problem, `pipeline.advance`, the merge rule and the release pass make no move on it, so the notice's "Nothing will move this run" is true. Sessions stay open and nothing is closed. `muster recover <card> --state <name>` or an archive ends the hold, as the notice says now. The hold reads the problem row that `states.settle` already writes (told only after 120 s): no new record. What breaks without it: at yolo, a run stored deciding-merge whose records say otherwise can still merge.

### 3. `BLOCKS`: one rule for what blocks (pull request 3; #432, #265)

One dict in `pipeline.py`, read by every review step: first plan review and first task review block on p1 and p2 (unchanged); branch review on p1 (unchanged); **a recheck blocks on a finding of the round before that is not fixed, and on a new p1. A new p2 or p3 from a recheck does not block.** The recheck brief numbers the findings it quotes, and the reviewer's JSON gains `"of": <number>` for one that is not fixed; muster, not the brief, applies the rule. New p2s go to the coder as notes with the plan, and into the pull request's comment, as kept p3s do (#195). The same notes go into the brief of each task's reviewer, which checks each one on the real code, where a p2 blocks as before: the human chose "does not block, goes to the reviewer" on 2026-12-17. A note from a task recheck goes to the branch reviewers the same way. At the plan round limit with no p1 open, the plan is accepted and its open findings are carried to the tasks as notes. **Choice (2026-12-17, in the plan for pull request 3):** they are not filed in an issue, as a task's are: every task's reviewer checks them on the real code, where a p2 blocks, so an issue would hold what a reviewer already has. A task at its round limit files as before (`fix`). The same rule serves the task recheck, which has the same wording.

With it, the small items of #265: Verify commands are joined with a newline before `)`, so a `#` comment ends at its line; a lenses file with one lens is filled to two from `DEFAULT_LENSES` where the branch review starts (`finish_tasks`), not in the parser that Home shares; `roles.reviewer_model` and `roles.prepare_command` call `config.repo_value`; `docs/muster/reference.md` says a hand edit of a draft pull request's description is replaced; `launch_run` checks for an existing run before it checks the push; a failed `adhoc.complete` after a merge is a run problem, not a log line; `fresh_request` builds its actions from the run as it is now, so a run with no agent offers no Send back.

## Cut and why

- **A generic stop framework** (classes, a plug-in for each code). A dict and eleven functions hold it.
- **Stopping a run on `differs` with Stop** (#389's own words). Stop closes sessions and drafts the pull request; a hold loses nothing and one command ends it.
- **Only p1 blocks a first plan review.** The waste in #432 was the recheck. `2026-11-30-fewer-stops.md` kept "p1 or p2 blocks" on purpose, and no run shows a first review wasting rounds.
- **Finding ids and a fixed mark in `findings.jsonl`.** The number in the recheck brief is enough for one round.
- **A new name for the request kind `build`.** About 40 places, and the word has one meaning there.
- **Renaming `activation` or `progress.state` itself.** Not in these issues.

## Open questions

None.

### Section 3: what the plan review settled

- A note is closed when the next reviewer that gets it does not report it again. The clean verdict does not count notes. A note that a branch reviewer reports again as a p2 makes the verdict not clean.
- A plan's p2 notes go to every task's coder and first reviewer. A task's p2 notes go to that task's later coder and to the branch reviewers.
- A run that is in a fix round when the new code starts keeps the old rule for that recheck (its feedback has no numbers).
- An `of` that names no line of the feedback is dropped. Every `of` in a first review is dropped.

## Deviations
- T1 commits f7398277, f0c4e324 — deviation: a 24th code `unfiled` (the human alone answers it, as before) for the stop on findings that could not be put in an issue; the codes `dialog`, `refused`, `skip-failed`, `plan-unpublished` and `conclude-refused` are new names for stops that passed no code or shared `publish`; the saved `why` of a blocked stop is now the row's words ("the agent writing the code stopped." and its note), so a retry's feedback line reads that; `STOPS` sits below `BLOCKED`, which its words need — not fixed: none
- T2 commit f6a3c904 — deviation: Retry after a failed plan publish accepts the plan in the same call, so the next session is task 1's coder (the plan's test said no session starts); the one-time reader of a steps record with no `code` key is dropped, against line 37 of `2026-12-13-facts-in-fields.md` (a run stopped by a muster from before 2026-12-03 gets a fresh agent on Retry); a test of `tests/test_plan_notes.py` now stops the accept with `refused`, because Skip at `plan-unpublished` ends the run; review p3 left as it is: a crash between the answer and the accept of `again` at the plan review runs the review step once more — not fixed: none
- T3 commits 119bd2c1, d8e01604 — deviation: a run ended by Skip at the last step saves `last_skipped`, and `skipped()` says "the last step", so Merge, `complete_skipped` and `not_merged` treat it as a run with skipped work (review p2); the read-back waits count under their own key `gh read back`, apart from `gh ready`; `push-refused` says "could not be made or pushed"; `MOVES` needed no new pair (`answered` moves asking to working first); `states.TRIES` is bound as a default, so the test makes that many advances; the test of a draft that stops the run became a test of a wrong pull request — not fixed: none
- T4 commit 1a7ec894 — deviation: 28 pairs of step and code, each with Retry and Skip; `at()` is one function that asks for the fixture of the step; the walk enters at `pipeline.stop` and answers by the real path; the idle sessions get no Stop receipt, so "again" is proved to start no session, and the tests of tasks 2 and 3 prove that the step then runs again; no separate review of this test file: the branch review reads it — not fixed: none
- T5 commit f48f5e69 — deviation: one sentence added after the task (a typed hint gets no fresh agent at the plan review) — not fixed: none
- review commit 83a78edc — deviation: a hint typed at the last step gets no fresh agent (its standby agent reads none), so the Retry text there has no hint sentence; `end_as_is` is the part of `finish_as_is` that a crash replay in `conclude_step` also runs; a pull request that is no longer open reads "is not open (closed or merged)"; `gh ready` counts as worked when the ready call worked; the recommend text and the status label of a run that skipped only its last step no longer say "a draft, plan on the branch" — not fixed: none
- review commit follow-up — deviation: the crash window the T2 bullet left as it is is closed: Retry after a failed plan publish saves `plan_accepting` before the answer is cleared, and the next flush accepts the plan without a review — not fixed: none
- PR 3, T1 commit 90536c16 — deviation: none; its review found a test Task 1 left on the old `blocking(F)` call (fixed in T2's commit) and that the comment said more than the table does (reworded) — not fixed: none
- PR 3, T2 commit 5898b01c — deviation: `tests/test_pipeline_unfixed.py` and `tests/contract/deviations.md` changed too, which the plan did not name: the round-limit tests now mark their open p2 with `of`, and "p3 notes" reads "notes" — not fixed: none
- PR 3, T2 review commit 55153eac — deviation: the kind of a review and the count of findings it confirms are now on the review's session record (`confirms`, set by `begin`), not read from the stored feedback: the step overwrites that text when it sends work back, and a crash before the sessions were cleared made the repeat read the review with the wrong rule. A recheck that keeps the old rule (a run in a fix round when this code starts) no longer files its open findings at the round limit: it asks. `plan_notes` leaves out a finding with `of` — not fixed: none
- PR 3, T3 commit 19da9a99 — deviation: none — not fixed: none
- PR 3, T3 review commit 12cfe589 — deviation: a reviewer restarted from a quiet stop keeps its session's `confirms`; `plan_fix` clears `plan_recheck` when its feedback is not a review's list, so a plan the accept refuses at the round limit gets a full review; a brief quotes at most 20 handed-on notes (`CARRIED_MAX`). A Skip at a `plan-rounds` stop carries no open finding, but the notes earlier rechecks left are still handed on — not fixed: none
- PR 3, T4 commit 1363e7fa — deviation: the walk has 36 cases (the two first reviews also get `p2-of` and `p3-of`), and a place `stray` that no case may hold; no fault found — not fixed: none
- PR 3, T6 commit 366f58c3 — deviation: the early check in `launch_run` runs only when a branch is known; the send-back option is dropped after `reruled`, which builds `questions` from the old request; the test of the launch lock now expects one read before the lock — not fixed: none
- PR 3, T7 commit 808f1b4e — deviation: built before T5 (other files) — not fixed: none
- PR 3, T5 commit 0eeb16e1 — deviation: `reviewer_model` tests `is None`, so an entry with an empty value still gives the agent's own default model — not fixed: none
