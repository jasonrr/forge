# Pipeline turns, locks and silent sessions (#264)

## Problem

At 0278e557, three diagnostic probes confirm: one run-wide Stop ends two ready reviewers; a working Claude session waits a simulated day without intervention; `flush.lock` stays held during checks. The first establishes ambiguous evidence, not a measured native-host premature-ready incident. Baseline: 240 pipeline/state tests and 21 archive tests passed. The three temporary diagnostic probes also passed; source and logs are in `/tmp/forge-264-*` on the investigating machine. Implementation must turn the reproductions into durable regression tests.

Archive's question cleanup already exists (`inbox.end_run` / `end_asks`); `test_archive_ends_the_open_requests_of_the_run_but_no_release_request` proves ordinary questions end and release questions survive. Verify completion separately, and keep both terminal paths covered before claiming #264 fixed. Old cards are no longer the store.

Follow `2026-12-01-no-waits.md`: working without tool completion can be healthy reasoning or a long tool. Follow native session identity and shutdown contracts from #715/#716. Fetched main includes #717 (7eda82d9), #716 and #715; reconcile main before implementation and again before merge, preserving their worktree/answer/shutdown behavior.

## Chosen approach

**Approved policy:** human said “agree ask first”: after 15 minutes without observable progress, offer **Wait / Restart** and preserve the session until an explicit answer. No automatic replacement. Final design/mockup approved by the human: “264 can go ahead” (2026-12-16, relayed by t3zm).

**Evidence and reviewer completion.** Extend the existing session evidence stream (`prompt-seen.jsonl`, read by `launcher.session_events`) with timestamped progress/Stop observations from native hook payloads. Keep run-wide activity files for their existing display callers; pipeline decisions read the session evidence. Bind a launch to its native session using its exact prompt receipt (`first_prompt_session`), and accept evidence only for that session and at/after its current prompt. Root-session prompt/tool completion/tool failure and native heartbeat events count as observable progress; another reviewer's or orchestrator's events do not. Subagent events with another native session ID do not establish completion or refresh the parent's clock. This does not claim to detect streaming output or a still-running tool in Claude/Codex: the prompt says **no observable progress**, not **dead**. No token-count/screen-motion parser or synthetic heartbeat.

For every reviewer independently, require ready status plus its own Stop after its latest prompt, or the existing 25-second continuous-readiness fallback with no newer session progress. Track that fallback on the session record, not a shared idle clock. A working reviewer always prevents completion. Queued events drain before judgment. Orchestrator activity cannot finish a reviewer or reset its clock. Legacy/missing/ambiguous identity gets no Stop fast path; use readiness fallback and prompt-time baseline, never another session's markers. Keep existing lost-connection and pi/omp recovery contracts; scope their activity evidence to sessions as well where available.

**Quiet prompt lifecycle.** While a Claude/Codex session is working, measure 900 seconds from the later of its latest prompt, latest matched progress event, or explicit Wait answer. A current-prompt receipt missing from an older record uses that record's prompt time as the baseline. Ask at the first flush at/after the threshold. Keep one outstanding quiet question for the run, naming the oldest overdue session deterministically; another stalled session can be asked about after this one is resolved. No orchestrator may answer it, even at yolo. Persist the request's target launch/session, prompt and evidence cutoff through the existing request and pipeline records; adopt after crash rather than duplicate.

**Wait** closes the question and grants the selected session a fresh 15 minutes from the answer time; it sends no prompt, changes no files and starts no agent. This reset is saved with the consumed answer so replay cannot extend it repeatedly. Other sessions keep their clocks. **New matched progress or completion before an answer** makes the question stale and resumes normal evaluation. A delayed answer cannot restart a session that has progressed, finished, changed prompt or been replaced. Requests made stale by archive/stop/completion likewise do nothing. Validate again under the run lock immediately before acting; generic typed text must not fall through to pipeline's Retry/note behavior. Accept only Wait or Restart for this question.

**Restart.** Explicit Restart replaces only the named session for the same step/task/lens, preserving other reviewers, their findings, worktree edits and commits. Revalidate current launch/prompt/native identity and absence of newer progress. Reuse `stopping.same_session` / `close_session` from #715: close only the original incarnation and confirm absence before starting its replacement. Known replacement means the old request is obsolete; uncertainty or close failure leaves a visible recoverable failure, with no replacement started and no unrelated pane touched. If an old launch lacks verifiable identity, require manual inspection/closure before recovery. Reuse the existing move/effect journal and session launch records to record replacement intent before close, then launch with the original brief/output path/model/lens and a new sequence number; resume that intent after a crash rather than close/start twice. Restart does not consume an automatic-retry allowance or add a fix round. Do not reuse generic whole-step Retry: it would restart healthy parallel reviewers. Reconcile a completed step before applying any pending quiet answer.

**Flush locking.** Limit `flush.lock` to timestamping and the existing one-time carry/migrations. Release it before all slow run reconciliation, GitHub reads and checks. Keep migrations serialized; a flush finding that short section busy returns as today. For each run, acquire its existing `launcher.launch_lock` without waiting, reload inside it, and hold it across that run's reconcile/check/transition. A second flush skips a busy run and advances the others; no new workers or processes. Existing reentrant locking supports nested pipeline/state operations. Preserve nonblocking event-drain locking and queued delivery; test lock ordering so hooks enqueue rather than deadlock. Full access sweep work must likewise acquire the run lock per run and skip busy ones, rather than hold an all-run sweep lock. Release retains its own `tick.lock`, decisions their request locks, and inbox its existing delivery guards; no broad outer lock is added. Preserve error isolation and run the remaining housekeeping even if one run is busy/fails. This allows a subsequent flush to advance other runs during a long check; it does not parallelize a single invocation.

**Scope and cost.** Reach pipeline turn evaluation/questions/answers/session replacement, launcher evidence reading/writing, hook/file-event ingestion, flush/sweep locking, request lifecycle and relevant fixtures/tests. Hook writers must remain nonfatal; timestamps on delayed file events must use observation time, not drain time. Reuse existing Home question rendering and explicit-answer APIs; no Home-specific controls. Native IDs and guarded close prevent a late answer from closing a later session. Extending the existing evidence stream and adding per-session idle/Wait/replacement metadata costs a few fields and observation records, but prevents cross-reviewer attribution and makes answered Restart recoverable; no second state store, service or credential ceremony. Final approval explicitly covers this trade-off.

Question mockup (existing question surface):

    No observable progress
    Branch review · correctness reviewer · Claude · session s7
    No observable progress for 15 minutes. The session still says working.
    It may be thinking or running a long tool. It is still running.

    [ Wait ]     Give this session another 15 minutes.
    [ Restart ]  End this session and start its review again.
                 Other reviewers and worktree changes stay.

Validation: regress one Stop/two ready reviewers, working reviewer, orchestrator Stop, newer prompt, missing identity and per-session fallback; Claude/Codex 899/900-second boundaries and unrelated activity; Wait reset/replay; progress/finish while question open; explicit-only answers; Restart stale target/identity uncertainty/close failure/crashes before and after close/start; surviving parallel reviewers and findings; archive and completion stale questions; two concurrent flushes with one blocked check, exactly-once same-run work, other-run advancement and nondeadlocking hook delivery. Run full engine suite and Ruff, affected Forge/Home checks if contracts change, then review-branch and #264 closing-reference verification before readiness/merge.

## Cut and why

No new dependency, process, scheduler, configurable timeout framework, heartbeat protocol or screen parser. No automatic restart from silence. No extra retry/skip/stop choices on this prompt; existing Stop/archive remain available elsewhere. No changes to sibling issue scope. Do not claim a new archive fix or close #264 until completion and all remaining requirements have evidence.

## Open questions

None. Human approved the full behavior/mockup and metadata trade-off (“264 can go ahead”). Proceed to forge:plan/build; do not merge or add `Fixes #264` until every requirement is satisfied.

## Deviations

- T1 commits d23e9c92, f284e68c — deviation: none; task review added regressions resetting readiness against a recorded new prompt even without bound identity — not fixed: none
- T2 commits fe41c504, 118f0b54 — deviation: bound launcher delivery receipts to the current prompt to prevent identical old briefs confirming a replacement; selected generated outputs are cleared before replacement reservation, as normal step launch does — not fixed: none
- T3 commit ae248556 — deviation: added #722 integration coverage proving native child activity stays session-bound tool evidence and never arms heartbeat silence; pipeline roles retain their disabled child-provider contract — not fixed: none
- review commit ffe93f16 — deviation: migrated the remaining conflict/crash/orchestrator fixtures from shared Stop markers to exact session receipts, preserving assertions and crash timing; whole-branch correctness/invariants/channel-safety reviews and full verification passed — not fixed: none
