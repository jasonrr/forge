# Pi subagent activity

## Problem

Issue #334: a pi parent can settle while its background child continues. Both `engine/muster/pi_events.ts` and `pi/extensions/track.ts` currently report Stop unconditionally. A boundary probe against the actual engine extension reproduced UserPromptSubmit then Stop with a child start and no completion. The probe must use native start `id`, not `runId`.

## Chosen approach

Approved by the human in the main conversation (reported by dispatcher t3zm: “both approved”). Consume native pi-subagents lifecycle events. A settled parent with active children remains Working. Emit Stop once the final child ends if the parent remains settled; resuming the parent keeps Working. Bind events to the owning session, handle duplicate, out-of-order and nested events. Native process-terminal observed can establish exit; pending/unknown cannot establish idle. No synthetic model-activity heartbeat. Reload must use native rehydration or explicit uncertainty that cannot claim waiting at prompt. Missing pi-subagents remains supported. Keep the engine and Forge independently packaged as AGENTS.md requires.

Verified installed contracts: pi 1.10.0 and pi-subagents 0.90.0. `subagent:async-started` carries `id`, `sessionId`, `pid`, `asyncDir`; `subagent:async-complete` carries `runId` (some emitters also `id`), `state`, `success`, `sessionId`. `task:subagent:lifecycle` carries `id`, `status` (started/completed/failed/aborted), optional parentWorkflowRunId. `subagent:process-terminal` carries `runId`, `state` (pending/not-started/observed/unknown), runnerProcessInstanceId. Follow the existing event transport, exception isolation, and lifecycle patterns in the two extensions; follow docs/learnings.md's warning that evidence for one harness does not prove another. Existing silence detection must continue to detect stalled sessions.

Native reconciliation uses pi-subagents' status RPC and uncapped fleet.totalActive rather than reconstructing a second child roster. A reload/resume whose native facts cannot reconstruct terminal-proof uncertainty stays uncertain (Working ages to Quiet) until native evidence resolves it or a fresh session replaces it; a parent turn alone does not erase uncertainty. SubagentActivity is an evidence-only transport event: it updates last activity without simulating a model heartbeat, answering a human dialog or claiming a new prompt.

## Cut and why

No dependency, persistent store, model request, new Home UI, cross-layer import, or general agent framework. The in-memory activity bookkeeping exists only because main-agent settlement does not describe child activity. Do not infer work from fabricated periodic heartbeats.

## Open questions

None requiring renewed design approval. Native reload reconciliation and uncertainty behavior must be proved in the plan and tests before implementation is complete. Any necessary persistent-store addition requires a new explicit tradeoff approval.

## Deviations

- T1 commit 2e810495, tests 2fdea5fd — deviation: none — not fixed: none.
- T2 commit 1516a6e6, startup correction 3469b9c8 — deviation: native RPC aggregate replaces duplicate child counting; restored-session uncertainty uses the approved conservative fallback. The architectural implementation used the configured opus model after the first coder returned without edits. Native startup metadata required a history discriminator rather than entry count — not fixed: none.
- review commit 772014c0, ordering regressions 23e16920 — deviation: native result completion cannot override pending/unknown process-exit proof. Removed redundant terminal bookkeeping; retain proof vetoes until matching observed exit — not fixed: none.
