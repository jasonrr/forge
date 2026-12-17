# Pi relay questions and default models

Status: approved by Jason through dispatcher t3zk on 2026-12-17. Issues #604 and #749, read in full with comments. Ownership remains governed by 2026-12-17-relay-chat-wrong-agent.md (#762).

## Problem and evidence

For #604, pi/extensions/track.ts forge_ask opens both sender.hold(PermissionRequest) and ctx.ui.select. A Home hook answer aborts the select locally. pi-acp 0.0.36 creates a separate session/request_permission with toolCallId pi-ui-<UI id>, and sends neither cancellation nor a matching completed tool update when that local dialog is aborted. The relay's op_answer already removes a directly answered ACP request. Its completed-tool matching cannot associate the forge_ask tool id with the UI id. Evidence: installed adapter dist/index.js handleExtensionSelect/requestExtensionPermission/extensionUiToolCall, and engine/tests/contract/relay/gate.json. This is separate from track ownership and is not superseded by #762.

For #749, relay.open_session only sets a model when self.model is supplied. The recorded adapter default is retired. An explicit model works. Before implementation, establish the current native pi settings/default resolution and reproduce the no-model case; do not hardcode a replacement model from the issue or pick the first available model. No later ownership decision changes model selection.

## Recommended choice for #604

In a relay pi session, forge_ask uses only ctx.ui.select, answered through the existing ACP question in Home Chat. Skip its parallel held hook request there. In a terminal session retain the held hook and local dialog. Detect the relay through its existing environment marker. Keep subagent behavior, abort cleanup and validation intact.

Trade-off requiring approval: relay questions would have one answer path in Home Chat and no duplicate held inbox question. This removes the competing path rather than adding request correlation state. The existing relay question protocol already closes requests answered through Chat and rejects late answers. No service, second store or new protocol is needed. Check cancellation and interruption as part of the fix, including subsequent questions and concurrent tools.

Alternative: keep both Home answer paths, and extend the extension/relay boundary to carry exact UI-request identity and completion. The adapter does not expose that identity to forge_ask today. Matching by title, options or any later update is unsafe with concurrent tools. This alternative requires more protocol work; do not implement heuristic correlation.

## Scope and verification

Trace all callers before changing them. Reach forge_ask, its extension tests and relay contract fixtures for #604; relay session creation/load/restart, existing native model discovery/settings helpers, all launch callers and their tests for #749. Reuse existing helpers; preserve explicit model precedence and loaded-session behavior. If native default discovery needs a further design choice, ask rather than guess.

Each issue needs a regression observed failing before its fix. Exercise relay and terminal question paths, first and late answers, cancellation, successive questions and unrelated concurrent tool updates. Exercise pi with an explicit model, no model and a loaded session, without changing other harness defaults. Audit touched paths for the same fault and fix those occurrences too. Update gate evidence only for checks actually performed.

After approval, write the implementation plan. Run the full engine suite and Ruff, relevant pi tests, hook checks, standards and glossary. Review, rebase on origin/main, resolve and test integration, then merge one PR under yolo's review gate. PR body must include Closes #604 and Closes #749 only once their fixes are complete. No fixes or issue closures are claimed by this proposal.

## Approval and investigation

Jason approved this design through dispatcher t3zk on 2026-12-17, including ACP-only relay questions and pi's native default, and required the Home row to show a relay question as needing the human.

#749 no longer applies on the current startup path: pi-acp 0.0.36 starts native pi without a model override. A read-only native RPC get_state and ACP initialize/session/new probe with pi 1.10.0 on PATH both returned openai/gpt-6.2-sol without a model configuration call. No model turn was sent. Closed #749 with this evidence; retain native defaults rather than duplicate the resolver. The global /opt/homebrew pi package is older than the managed pi on PATH, so inspect the actual executable when comparing versions.

Home's covered-run projection deliberately ignores terminal status. With no held hook, a relay's ACP question must be recognized from its current relay agent's blocked status for Full access rows. Preserve the engine's lifecycle precedence for removed/unavailable, merged and released runs; do not let a stale relay status revive settled work.

Verification scope: no engine change is planned after #749 proved inapplicable. Per AGENTS.md, skip the local engine suite for an empty engine diff; final-head CI runs it and Ruff. Full forge checks still run locally.

## Deviations

- T1 commits 694ce742, 5ed58217 — deviation: cancellation audit found an already-aborted tool signal was ignored; its regression failed first and the existing abort controller now starts aborted. Initial regressions failed with 3 held requests instead of 0, and flight instead of needs. Scoped verification passed 39 pi tracking tests and 180 Home model/relay tests. — not fixed: none
- #749 closed without code after native and ACP startup selected the same default; retained explicit model precedence and native resolution. No new model resolver or provider fallback was added.
- review commit 5f2c070d — deviation: all three review lenses confirmed completed delivery history hid a subsequent ACP question. A new regression failed first; only unresolved waiting/sending/uncertain deliveries now suppress the relay waiting projection. — not fixed: none

## Final verification

Local full Home: 701 passed; full pi extensions: 47 passed. Focused relay engine: 45 passed; six direct relay assertions covered concurrent unrelated completion, answer closure, late-answer refusal and idle. Show: 159 passed; Forge Open: 8 passed; document-save Python: 14 passed. All listed Forge hook and script checks passed; routing import and diff whitespace check passed. No engine files changed, so AGENTS.md permits skipping its full local suite and Ruff; final-head CI runs both. Rebased on origin/main before merge. No live model turn was sent; startup-only native/ACP probes and synthetic question/row checks are not live contract proofs.
