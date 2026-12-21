# Facts in fields: the engine reads no words made for a person

Paths are from `engine/muster/` unless they start with another folder. From the architecture review of 2026-12-13 (candidate 3) and the human's answers in that conversation, marked (A1) to (A15). Followed: `docs/decisions/2026-12-12-one-run-record-no-cards.md` (no fact about a run has a second copy; old records stay readable), `2026-12-07-one-run-state.md` (the run state is worked out from records, so a record must say its fact), `2026-12-08-run-state-five.md` (who is taken in for a release), `2026-12-04-glossary-renames.md` (one-time rewrites of saved files), and `docs/learnings.md` lines 267, 664, 666, 910, 916, 918 and 943.

## Problem

The engine learns facts by reading words it wrote for a person. `states.build_fact` reads "merged" and "queued" from the first words of a request's outcome (`states.py` :190, :192, :1018; the code marks it `ponytail:`), so a change of wording can put a run in the wrong run state. It already did: a Full access merge writes `Merged PR #3` with no emoji (`decisions.py` :1115), and `build_fact` reads that as "sent-back". The same fault is in 17 places. On a request: the outcome (above, and `sendback.py` :11, which compares it with three whole messages), the reason a question was handed up (`orchestrator.py` :54 reads the first line of the question text), which question it is (the header shown to the person: `pipeline.py` :1649, :1968, :2026, :2408, `adhoc.py` :603, `progress.py` :144, and the keys of `orchestrator.TABLE`), a failed check (`release.py` :74 reads a sentence), and a pattern over the request's text (`decisions.py` :483). Outside requests: a reason a function returns (`adhoc.py` :265, :427 test the first words; `decisions.py` :971 looks for " is CLOSED"), a problem of a run found by its text (`states.py` :826, :855, :876, :902, :997), and the pipeline record (`pipeline.py` :138 an invisible first character, :2075 and :2085 the label of a choice, :1198 the words "[recheck] "; `orchestrator.py` :71). Ten reads and nine writes also repeat the tuple `("open", "answered")`.

## Chosen approach

1. **The rule** (A5, A8). No engine code learns a fact from words that muster wrote for a person. A fact that code reads is a field with a fixed set of values, saved in the same write as the words. The words are made from the field, never the field from the words. Input from outside (what a person typed, an agent's file, `git` or `gh` output, a hook payload) is still parsed, once, where it comes in. One design, three pull requests, in this order (A8, A14).

2. **The module that owns a record owns its facts** (A15). For each fact there is one function that saves the field and makes the sentence from it, and one function that reads it. Both are in the owning module: `decisions.py` for a request, `states.py` for a problem of a run, `pipeline.py` for the pipeline record. No other file reads or writes the raw key of such a fact. So a field and its sentence cannot disagree, and there is one place to look. A test holds it for the keys whose names are their own (`handed_up`, `advised_by`, `verdict`, `note_by`): outside the owning module, no file under `engine/muster/` names one. Other records also use the names `result`, `ask` and `failed`, so for those the review of each pull request checks it.

3. **Pull request 1: a request says its facts** (all in `decisions.py` and its callers; no new file).
   - `result` (A1, A2): `merged`, `queued` or `delivered`, and no other value. Every writer of those outcomes saves it with the outcome: the merge (`decisions.py` :1115, :1117, :1461), the queued merge (:1127, :1467), `effects.note_merged`, and the delivered send-back (the feedback request, and the copy on its build request at :965). A request that leaves `queued` for `failed` (`states.queue_ended`) gets `result: null`. `build_fact`, `queue_ended` and `sendback.arrived` read the field. A Full access merge saves `result: merged` too (A4); nothing reads it for such a run yet (#453).
   - `handed_up`: the reason, saved by `pipeline.hand_up` in the same update as `holder=None`. `orchestrator.why_of` is deleted.
   - `ask`: which question a held question is: `root-cause`, `pipeline`, `blocked` or `build`. The requests that muster makes save it, the steps record's `asking` (run.json's `pipeline_state`) holds it beside `header`, and `orchestrator.TABLE` is keyed by it. A Release request already says it in `release.ask`: `progress.py` :144 reads that.
   - A saved reading of the checks keeps `verdict` (`green`, `wait`, `no`) and `failed` (the name of the failed check, or null) beside `result`. `release.failed_check` and the tests on `"passed"` and `"running"` read those. What `muster status --json` prints as `checks` does not change.
   - `decisions.advised` no longer runs a pattern over the text: the request keeps who recommended in `advised_by`, and the exact lead is built from it and swapped.
   - `decisions.PENDING = ("open", "answered")` is the one name for "asked, and no step has taken it" (A1). The ten reads and nine writes use it. `decisions.OPEN` (three statuses) and `track.py` :530 (four) mean other things and stay.
   - **Old files are fixed once, by the engine itself** (A3, A10): a step beside `carries.carry()` in `runs.flush` (`runs.py` :284), before the loop over the runs, with a marker file as `carries.py` has. It writes each new key only into a record that lacks it: `result`, `ask`, `handed_up`, `advised_by` in `decisions/` and `decisions/archive/` (the two older send-back messages of `sendback.SENT` too), `verdict` and `failed` in the saved readings, and `asking.ask` in each run's steps record. It is the only code that still reads the old words, and a comment says so. After it, `sendback.SENT` is deleted. Each pull request adds to the step only the keys it brings (A15). The step has an end: pull request 1 opens an issue to delete it, and it is deleted when the marker file is on every machine that runs muster. Proof: real records copied to a scratch `MUSTER_HOME`, each run compared before and after (learning 944).
   - **The check of the rule:** `tests/test_state_walk.py` passes with the words of every outcome, header and hand-up line replaced by other words.

4. **Pull request 2: problems and the pipeline record.**
   - A problem row of a run always has a `key`, and a `failing` row keeps `what` (the name of the outside command). `states.failed`, `states.problem`, `states.clear` and the told-key find a row by `kind` with `what` or `key`. `clear` loses its `part` and `start` arguments. The once-step gives old rows their keys.
   - The steps record (run.json's `pipeline_state`) keeps `note_by` beside `note` (the invisible character `BY_ORCH` is deleted), and `choice` (`retry`, `skip`, `stop`, `fix`, `leave`, `roll-back`, `note`) beside `decision`, worked out once where the answer comes in (a tap gives the chosen option; typed words are input). A finding in `findings.jsonl` keeps `lens`. A question keeps `again: true` beside `own_pick`, so `orchestrator.lines` reads no words.

5. **Pull request 3: reasons that functions return.** `decisions.refusal` and `decisions.rereview` give a pair: a code and the sentence. The codes that callers test are `closed` and `busy`. `decisions.closed` and `adhoc.py` :265, :427 read the code.

## Cut and why

- **A value of `result` for every other ending** (left open, not sent, superseded): no code reads one (A2).
- **`result` in `muster status --json`** (A6): that output lists only open requests, and a result exists only on a closed one. The contract with Home does not change.
- **A script run by hand** for the old files (A10): the engine follows `main`, so there is a gap between the merge and the script in which a merged run reads as sent back (learning 658).
- **A fall-back to the old words in each reader:** the word reading would stay for ever. The cost of the once-step in its place: a command that runs after the pull and before the first flush (at most one timer tick) reads an old record with no field. All of it heals at that flush but one thing: a `muster recommend` in that gap counts no delivered send-back and saves that count on its new request. So after the pull, `muster flush` is run once on each machine.
- **The one-time readers of an older muster's records** (`events.py` :110, `carries.py` :81, `pipeline.py` :2200) stay (A9): those records have no fields. Each gets a comment that says it is such a reader.
- **A test that greps the code for `startswith`:** it would fail on honest parsing of input. The changed-words walk is the check.
- **The release of a Full access merge (#453)** is its own design, built right after pull request 3 (A11, A15): it is a feature, not part of this rule, and it reads the pull request's state, not the new field. The human's answers for it are on issue #453.
- **#563** (the result of a release for a Sandboxed run that is gone) is not fixed here.

## Open questions

- When is the once-step deleted? When the marker file is on every machine that runs muster. Pull request 1 opens the issue for it.

## Deviations

- T1 commit bca2d757 — deviation: none — not fixed: none
- T2 commit 3608d5dc — deviation: none — not fixed: none
- T3 commit 1e2ac75d — deviation: none — not fixed: none
- T4 commit 4691152c — deviation: none — not fixed: none
- T5 commit 5e4aa16c — deviation: none — not fixed: none
- T6 commit a757ee51, 9271de11 — deviation: the carry also skips a request file that parses but has no status (KeyError), so it cannot stop the records after it; the proof on real records printed only 4 expected differences (Merged PR #n) — not fixed: none
- T7 commit 699159b9, 530847ca — deviation: one test more than the plan names: the readers of a question header are counted in the source, because the walk with other words does not reach the request that pipeline.stop finds again after a crash — not fixed: none
- T8 commit ba4c7994 — deviation: none — not fixed: none
- review commits 2c4861f4, 4a04357f — deviation: `carry_facts` also adds the fields to a move that was cut off before the update (`old_move`: `run.json` `state.next.args`), which the design did not name — not fixed: none
- review, accepted — the gap before the first flush has two more effects than "Cut and why" names: an agent that stops on its Blocked note in that gap gets a second Blocked request, and a merge or a send-back that an older process ends after the first flush keeps no `result`. Both need the minute of the update, so the pull request says: no merge or send-back in progress, pull, then `muster flush` at once — not fixed: none

Pull request 2 (#587):

- T1 commit f52ce2a2 — deviation: none — not fixed: none
- T2 commit b98d6f5d — deviation: none — not fixed: none
- T3 commit 88df7e0c — deviation: none — not fixed: none
- T4 commit 1b0f2c97 — deviation: none (the review repeated two things the plan accepts: `answered()` does not clear `choice`, and `orchestrator.py` holds the labels as input words) — not fixed: none
- T5 commit 23bf9a2c — deviation: none — not fixed: none
- T6 commit 22f46914 — deviation: none (the review noted, and I left, two harmless leftovers: an empty lock file for each archived request, as `carry_facts` made, and a temporary `findings.jsonl.carry` after a full disk, which the next flush writes over) — not fixed: none
- T7 commit none (no file changes) — deviation: none; the proof ran on this machine's records at 22f46914 and printed only what the plan allows, with no "logged in" line — not fixed: none
- T8 commit 34709881 — deviation: none — not fixed: none
- review commit c397d2a1 — deviation: four changes in the one-time step that the plan does not name. `old_move_2` adds no `note_by` to a patch with an unmarked note when the steps record has one (newer code saved that patch), and the move is written before the steps record, so a crash between the two writes reads the same again. A problem row that is not an object is kept as it is and stops no other fact of its run. `findings.jsonl` is written by the new `core.save_text`, which `save_json` uses too, so it is on the disk before it replaces the old file. The manual says which rows keep `what` — not fixed: none

Pull request 3 (#588):

- T1 commit 12c4f04c — deviation: none — not fixed: none
- T2 commit e2b7e489 — deviation: none — not fixed: none
- T3 commit d3d1d5ba — deviation: this task's two places (`cleanup.ask`, `pipeline.blocked_note`) are not in item 5 of "Chosen approach"; they are the same fault, found by the review of the plan, and the human's rule is the same treatment in the same design. One test more than the plan names: the second path to `cleanup.ask`, a request made later for a saved warning — not fixed: none
- T4 commit 58aceb55 — deviation: none (three comments, written with no coder of their own) — not fixed: none
- review commit 7a40ba59 — deviation: two tests that the plan does not name, for two readers of a code that no test held (the merge's second read of the pull request, and `adhoc.revised` on a busy re-review); no code changed — not fixed: none
