# One name for each state: PR 2 of #728

**Design:** `docs/decisions/2026-12-17-stops-states-and-rechecks.md`
Branch: `feat/state-names`
Whole-feature verification: `bash scripts/test-engine.sh && (cd engine && uv run ruff check muster tests) && node --test home/*.test.js && bash hooks/glossary.test.sh`

Jason answered No on 2026-12-17: an unfinished last step remains `finished-skipped`, with the existing `last_skipped` fact and accurate words. Implement section 2 only. All six issues apply: #375 #376 #385 #387 #389 #411. Request kind `build`, orchestrator ask `build`, and stored state `finished` retain their meanings.

Prior art: `docs/decisions/2026-12-07-one-run-state.md`, `2026-12-10-one-stored-run-state.md`, `2026-12-13-facts-in-fields.md`, `2026-12-16-stop-run.md`. Follow `docs/learnings.md` lessons: real entry-point walks and all exits; preserve pending moves during carries; close orchestrator as well as step sessions; run walk completeness under xdist; test crash repeats and records from before the change.

## Task 1
**Rename work steps and carry saved records**

**Exists because:** #375/#376 leave a live run or its crash replay using ambiguous names; a null step must never revive ended work.
**Model:** sonnet
**Files:** `engine/muster/pipeline.py`, `engine/muster/states.py`, `engine/muster/runs.py`, `engine/muster/decisions.py`, `engine/muster/conflicts.py`; affected engine tests including `test_pipeline_steps.py`, `test_moves_pipeline.py`, `test_pipeline_bug.py`, `test_conflicts.py`, `test_states.py`, `test_state_walk.py`.
**Interfaces:** pipeline step `build` becomes `deciding-merge`; ended `finished`/`left` steps become null. Existing `stopped` stays. Stored state distinguishes outcomes. Request kind and orchestrator ask `build` stay.
**Steps, test first:**
1. Add failing probes for yolo conclude, ordinary conclude, conflict completion and dismissed bug completion asserting exact steps. Add old live-record probes for build/finished/left and pending `state.next.args.patch.step`. Assert migration preserves pending effect order, done list, move number, target state, and completes without repeating a done effect.
2. Follow central `pipeline.load`, the one-time `decisions.carry_facts_2`/`old_move_2` migrations, and `states.carry` locking. Normalize saved step values on first read under lock, including a pending move's step patch before it replays. Preserve the existing stored state, skipped facts, effects and failure behavior. A migration must persist, rather than only change the loaded copy. Do not discard `next` to permit migration.
3. Rename step dispatch and comparisons throughout pipeline, including NO_SESSION, advance, retry/skip selection, conclude and build finish replay. Write null on completion, including conflicts. Change `runs.ended` and `decisions.skipped_pipeline` to use stored outcome/skip facts where they previously inferred it from finished. Retain build request fields and function names that describe their work. Grep every old step consumer and update it.
4. Update states.FACTS, STEP, AFTER, row predicates and actor comparisons. A null step maps to the existing none fact. Dismissed has no work step; recorded remains unbuilt until Task 3. Preserve finished-skipped/last_skipped behavior. Remove #375 difference comments and table-test exceptions. Update affected tests without disabling their invariant checker.
**Verify:** `bash scripts/test-engine.sh tests/test_pipeline_steps.py tests/test_moves_pipeline.py tests/test_pipeline_bug.py tests/test_conflicts.py tests/test_states.py`

## Task 2
**Use merged for resolved merge status and normalize old engines**

**Exists because:** #376 makes progress and Home use finished for a merged run as well as a ready pull request.
**Model:** sonnet
**Files:** `engine/muster/progress.py`, `engine/tests/test_progress.py`, `engine/tests/test_states.py`, `engine/tests/contract/status/`, `home/model.js`, `home/model.test.js`, `home/contract.test.js`.
**Interfaces:** progress.state returns merged for resolved merges; Home's `runs` loader maps legacy finished to merged only when `run_state` is absent. Covered finished still means a ready pull request. Read home/AGENTS.md.
**Steps, test first:**
1. Add failing progress tests for both resolved merge branches (activation known and unknown). Add Home tests for uncovered legacy finished, uncovered merged and covered finished. Assert Done and track-ownership behavior, not just the parsed key.
2. Change both resolved merge returns to merged, preserve activation evidence and wording, remove #376 difference comments/test entries. Follow the existing `runs(status, backend)` normalization and covered branching. Update RUN_SETTLED, over and legacy Done consumers to use normalized merged; do not override a stored state or rename legitimate finished state fixtures.
3. Update status contract fixtures and expected Home output. Follow existing model/contract test patterns and retain tests for older engine compatibility.
**Verify:** `bash scripts/test-engine.sh tests/test_progress.py tests/test_states.py && node --test home/model.test.js home/contract.test.js`

## Task 3
**Record or dismiss a root cause with checked publication**

**Exists because:** #385's Leave it loses the distinction between recording evidence and ending without recording; recorded cannot be reached.
**Model:** sonnet
**Files:** `engine/muster/pipeline.py`, `engine/muster/effects.py`, `engine/muster/states.py`, `engine/muster/orchestrator.py`, `engine/tests/test_pipeline_bug.py`, `engine/tests/test_orchestrator_root.py`, `engine/tests/test_moves_pipeline.py`, `engine/tests/test_states.py`.
**Interfaces:** Root cause choices: Fix it, Record it, Dismiss it, plus Roll back where already allowed. Recorded publishes cause and reproduction evidence to run.issue or opens an issue. Dismissed publishes nothing. Both end work with null step. Yolo allows Fix it/Record it only.
**Steps, test first:**
1. Add failing normal-bug and deploy-debugger tests for record/dismiss. Existing-issue record posts cause and actual repro.sh content/instructions; absent-issue record creates an issue. Dismiss and typed stop/skip post nothing. Typed notes still fix. Publication failure must leave a retryable pending move, not recorded; crash after publication and replay must publish once. Assert closure of orchestrator and step sessions.
2. Follow complete `pipeline.leave`/`adhoc.report_completion` ending, `effects` registry and `states.move` checked effects. Reuse replay-safe publish.issue_comment/open_issue markers and the issue-filing pattern in pipeline.file_unfixed. Snapshot publication inputs and stable since time in move args before effects. Keep run.issue as its existing issue number; do not replace it with a URL. For a new issue, the stable publication marker and open_issue read-back recover its URL on replay; if open_issue returns holds=False, add the snapshot as an issue_comment with its stable comment marker. Retries must not create another issue or change evidence. No separate journal.
The publication snapshot in move args is `record: {repo, issue, title, text, marker, since}`. Here repo is run.repo, issue is run.get("issue") (existing number or null), title is `Root cause: ` plus adhoc.said(run.title, 120), marker is `root-cause-<card>`, and since is the UTC first-attempt time minus pipeline.ISSUE_SKEW, formatted as pipeline.file_unfixed does. Read `runs.run_dir(card)/root-cause.md` and `repro.sh`: these are muster's sanitized copies from debug_step, not the writable role outputs. Build text as a heading naming run.title, a `## Root cause` section containing the saved cause, and `## How to see the failure` containing the full saved script in a fence longer than every run of tildes in it, plus `Run from the repository root. An agent wrote this script; read it before running it.` Follow root_design's fence construction, without its false claim that the person chose Fix it. Do not execute repro.sh. Missing/unreadable/empty cause or script means no GitHub publication, no completed answer and no terminal state: retain the answered request and report the read failure as the existing run problem; retry after evidence is restored. Add tests for each missing source, preserving the request and sessions. The snapshot is prepared only once before its move starts; checked effect failures use the existing pending-move retry mechanism.
3. Replace leave choice with record/dismiss and root_kind mappings; typed stop/skip/stop the pipeline mean dismiss. Old saved Leave it answers remain dismiss compatibility. Keep Fix it/notes and deploy-notification behavior. For deploy debugger completion distinguish recorded and dismissed while preserving rollback already in flight.
4. Give recorded real P/D facts with no work step; remove unbuilt=385 and update row tests. Recorded/dismissed may share facts because stored state supplies the outcome. Remove both from states.move's stop-settlement exception. Change orchestrator allowlist and tests: at yolo never Dismiss it or Roll back.
**Verify:** `bash scripts/test-engine.sh tests/test_pipeline_bug.py tests/test_orchestrator_root.py tests/test_moves_pipeline.py tests/test_states.py`

## Task 4
**Give Not live accurate answer paths**

**Exists because:** #385/#411 leave fallback settlement untested and call an unanswered request a human Leave it choice.
**Model:** sonnet
**Files:** `engine/muster/release.py`, `engine/muster/effects.py`, `engine/muster/pipeline.py`, `engine/muster/track.py`, `engine/tests/test_release.py`, `engine/tests/test_release_decisions.py`, `engine/tests/test_pipeline_bug.py`, `engine/tests/test_state_walk.py`.
**Interfaces:** fallback Not live offers Roll back when allowed, Record it, Dismiss it. Record publishes change, failed check and output through the checked publication effect. No answer says exactly `Ended with no answer`. Existing rollback continues.
**Steps, test first:**
1. Add failing tests through release.settle_failed for record/dismiss/no-answer, repeated settlement after publication failure and crash, one publication, no post for dismiss/no answer, accurate outcome, and an already-started rollback continuing.
2. Follow ask_failed/settle_failed/ended/question. Reuse Task 3 checked marker-based publication scoped to the fallback run's issue. Snapshot evidence before publishing; do not complete the request before publication succeeds. Preserve durable release terminal status preventing another debugger on next pass, and existing release change vocabulary. New stored run outcomes must match the state's table.
For the fallback snapshot use the request being answered (`req.run_card`), not a new lookup of whichever change is newest at replay. Load that card with runs.load for its repo and optional issue number; if no issue, open one in that run's repo. The payload is `record: {repo, issue, title, text, marker, since}` as Task 3, with marker `not-live-<request id>`, title `Not live: <repo> <deploy sha first 7>`, and the same ISSUE_SKEW since rule. Evidence is the failed deploy matched by req.release.repo/branch/sha through failed_deploy: d.sha, deployed_to(rec, d), d.commits, d.why, d.output; list its carried changes from cards_of(rec)[0] (each number, sha and title), the configured config.repo_value("live_check", repo) when present, and d.failed_run (or d.run) URL when present. Read failed-step log with existing read_log(repo,d), which already returns an explicit diagnostic if it cannot read it. Compose a header identifying repo/branch/sha and PR changes, the failure reason and live-check command (or `No live check configured; the deploy failed`), then quoted_failure(log, d.get("output") or ""). This preserves its cleaning, quoting and ISSUE_MAX bounds. Missing optional output/log/URL is represented accurately as absent, never fabricated; a missing/mismatched deploy is a superseded request, ends with no answer and publishes nothing. Save this complete snapshot before effects so a newer deploy cannot alter a replay's issue or evidence. Root-cause questions for deploy debuggers use Task 3's own run/card/evidence, rather than fallback snapshots.
3. Replace fallback options and normalize labels, accepting saved Leave it as dismiss. Missing/archived/superseded requests end with no answer and publish nothing; update track/release wording. Do not attribute these to a person.
4. Replace both direct `release.ended(RUN_DEPLOY, 'left')` walk shortcuts with real answers through release.settle_failed and pipeline.act, respectively. Register newly reachable recorded moves and cleanup exit; remove resolved #385 exceptions/comments. Include both choices and both question paths.
**Verify:** `bash scripts/test-engine.sh tests/test_release.py tests/test_release_decisions.py tests/test_pipeline_bug.py`

## Task 5
**Check C/D records and walk their moves**

**Exists because:** #387 exempts conflict and deploy-debugger runs from the state invariant and working-to-gone has no walk.
**Model:** sonnet
**Files:** `engine/muster/states.py`, `engine/tests/conftest.py`, `engine/tests/test_states.py`, `engine/tests/test_state_walk.py`, `engine/tests/test_state_walk_words.py`, affected conflict/release/pipeline fixtures.
**Interfaces:** states.check, quiet and global test checker cover C/D. No new record or API.
**Steps, test first:**
1. Add failing C/D mismatch probes and quiet probes. Add one fixture for each applicable C/D state alternative: launch/failure, working, ask/answer, recorded/dismissed, stopped, conflict completion and gone. Assert legal mixes fit their stored row, illegal ones give differs.
2. Remove C/D skips in check/quiet/conftest. Fix actual faults and inconsistent fixture setup revealed by enabling checks, with a pre-fix regression for each; add no skip list.
3. Follow existing conflict/release fixture and state-walk registration patterns. Add real conflict working-to-gone walk, each C/D move and new recorded cleanup move; remove corresponding NOT_WALKED entries. Keep completeness under the existing xdist group. Prove answer/completion walks fail when their actual effect is broken, rather than calling final state-writing helpers directly. Test crash repeats and old-code records beside the walks.
4. Run full state walk separately, rather than bundling its roughly two-minute serial baseline into broad per-task verifies. Keep old state-word tests consistent and leave no closed-issue exception.
**Verify:** `bash scripts/test-engine.sh tests/test_state_walk.py`

## Task 6
**Hold inconsistent runs without closing their sessions**

**Exists because:** #389 promises nothing moves the run, but automatic steps, merge execution and release can still move illegal records.
**Model:** sonnet
**Files:** `engine/muster/states.py`, `engine/muster/pipeline.py`, `engine/muster/release.py`, `engine/muster/decisions.py`, `engine/muster/runs.py` only for pass ordering if needed; `engine/tests/test_states.py`, `engine/tests/test_pipeline_runs.py`, `engine/tests/test_release.py`, `engine/tests/test_release_decisions.py`, `GLOSSARY.md`, `docs/muster/reference.md`.
**Interfaces:** one states predicate reads existing open differs rows from states.record; no new hold state/record. Existing confirmed differs timing stays 120 seconds. Correct recovery/record sweep or archive ends hold. Sessions and requests stay open.
**Steps, test first:**
1. Add failing probes with an actual open differs row: pipeline.advance performs no action/answer consumption; merge_rule permits no automatic merge; shared locked merge execution (including an already-answered tap) reaches no GitHub merge; release pass does not advance this run, answer its request or move a deploy branch carrying it. Assert no session/orchestrator closure. A sibling unrelated run/repository still progresses; a younger release carrying the held commit cannot bypass it.
2. Follow states.record/clear and existing release per-change/carried-change checks. Add one small shared predicate. Guard states.settle before both finish of a pending move and launching-to-working repair, and pipeline.advance before step replay/answer action, release.merge_rule, and decisions._merge_locked before marking execution. Guard release.follow_states before state projection. Filter held changes from release mutations and prevent shared deploy containing one, including rec.moving crash replay and younger carrier paths. Do not globally block states.move: archive/recover and reconciliation must work. Reuse existing release lock/check ordering and do not introduce a second copy of state.
3. Add recovery test: choose corrected stored state through muster recover --state, confirm existing differs row clears, then work resumes. Archive test proves normal cleanup remains allowed. Check continues running while held so corrected records clear the hold. Distinguish initial transient observation from the confirmed open problem; do not freeze every mismatch immediately. Preserve pending move evidence; hold never drops it. Add a flush-level regression with open differs and a pending move whose effects would close sessions: states.settle must not replay it before pipeline.advance sees the hold. Test launching-to-working repair under the same hold. Archive/recover remain explicit exits; corrected records can clear differs through the sweep before pending work resumes.
4. Update glossary/manual with null ended step, deciding-merge, Record it/Dismiss it and hold/recovery. Retain finished-skipped last-step meaning. Remove resolved issue markers only; no unrelated terminology cleanup.
**Verify:** `bash scripts/test-engine.sh tests/test_states.py tests/test_pipeline_runs.py tests/test_release.py tests/test_release_decisions.py`

## Completion

Baseline before implementation: state tests and walks, 180 passed in 142.33 seconds.

Run whole-feature verify and review-branch. Each issue regression must fail on its pre-fix implementation; fix root cause, every caller and same-kind faults in touched files. Rebase on origin/main before merge. PR body has separate `Closes #375`, `Closes #376`, `Closes #385`, `Closes #387`, `Closes #389`, `Closes #411`, `Closes #728` lines. #728 closes only on merge. The final action on every exit path is `hc send t3zk "state-names: <done|blocked|failed> — PR #<n> <url> | suite <N> OK | not fixed: <issue ids or none> | needs human: <one line or none>"`. If send exits nonzero, run `hc wait t3zk --timeout 100` and resend, up to three retries. Exit 3 or 11 means the dispatcher is gone: stop retrying and tell the human. After exhausted retries tell the human the report could not be delivered. No build dispatch from this planning task.
