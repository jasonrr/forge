# Answers remain owned until delivery

> Superseded in part (2026-12-21): the retry until the agent is ready and the typed queue. An answer kept until the same session accepts it stays. Nothing is typed into an agent's terminal now: `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md`.

## Problem

#335 reports a design answer discarded while its agent works. The old `_type_design` producer was removed in `f6a0ddbe`. Today feedback uses `decisions._send` and held questions use `bridge.wait`; surviving legacy requests must fail visibly without reviving the deleted builder.

## Chosen approach

The human approved retaining an answer until the same session can accept it, showing waiting/delivered/uncertain/actionable failure, and requiring explicit approval of each revised design. “Approved with changes” means revise and ask again before building.

Reuse decision JSON, per-request locks, native transports and the audit. Add `delivery` with phase waiting/sending/delivered/uncertain/failed, immutable target/revision, prompt hash and reason. Bind the request's advertised session at creation in recommend/make_feedback and validate it again when accepting the answer, before execution can be deferred. For Full access use session ID plus PID/start time when available; for roles use provider session ID or an established session-specific evidence epoch. Name/path/pane/settings alone are not process identity. If identity cannot be established, retain the answer and report failure; never choose a newer session. PR/head and immutable feedback identify feedback revisions; held questions use session, tool hash and proposal.

Busy feedback stays answered/waiting. `inbox.sweep` retries after validating identity, revision and Stop. Persist sending before transport. Matching prompt evidence must name the same session and attempt; restart while sending checks evidence and otherwise reports uncertain, never blindly resends. Late evidence can resolve uncertainty. A changed revision, supersession, replaced/dead session or Stop cancels a waiting answer visibly. Unknown readiness may wait without claiming delivery.

Held questions keep their native hook response channel and first-answer/pane-answer precedence. Successful hook output is recorded as transport delivery with the words “Sent through the hook; agent acceptance unconfirmed”; ambiguous interruption remains uncertain. Revalidate proposal digest immediately before output. Parallel questions coexist; only the same proposal key with changed digest supersedes. A proposal-bound answer without verifiable proposal path/digest fails visibly, never inferred from prose. Never type a held permission answer into a terminal or replay it to a replacement. Legacy design answers whose revision/session cannot be validated fail with retained text and the instruction to open the current design and obtain a fresh approval request. A v2 answer never authorizes v3.

Implement #386 first; its persisted Stop request cancels waiting delivery. A transport call already in flight cannot be recalled and remains uncertain until evidence resolves it. Home receives a list of redacted delivery facts on run rows, including archived outcomes. All unresolved deliveries remain visible in creation and ID order. The latest terminal outcome per proposal, pull request or standalone question follows. Actions are instructions to inspect the original session or obtain a fresh request, never a resend button. It shows: “Answer waiting for delivery,” “Answer delivered,” uncertainty with inspection guidance, or failure with an action. An answered question stops asking again; a new question remains separately answerable.

Tests prove busy-to-idle, restart before/after send, late evidence, replacement, Stop/archive, changed head, stale v2/v3, held-hook precedence and explicit revised approval through status and Home. `Fixes #335` is allowed only after all pass and the final PR body/closing links are verified. Removed historical production is documented; safe actionable legacy failure satisfies that unsupported path. Never close manually. Follows facts-in-fields and Home engine actions decisions; no duplicate queue or transport.

## Cut and why

Ordinary Full access Reply keeps its existing native queue semantics; labeled question answers never take that bypass. No daemon, queue directory, arbitrary busy timeout or revival of the removed builder. The existing request store owns delivery; no stated requirement is cut.

## Open questions

None. Missing verifiable session/revision is an actionable failure, not authority to guess.

## Deviations

- T2 commits d664af19 and 30bf8c57 — deviation: a proposal pin also requires the original session and tool hash because the directory is shared by parallel dialogs. Ambiguous historical pins fail visibly. Unscoped integration coverage remains pending under #335.
- T1 commits 188069ec and 86b0ee73 — deviation: recheck the bound pane without counting another live pane as a replacement. The approved scope amendment preserves native pi and omp prompt, session and reset evidence through the existing hooks and updates the integration fixtures. The role hook records a reset before its normal handling skips that event.
- T3 commits 859a17e8, f65e2dce and the status follow-up — deviation: show the latest terminal outcome per scope alongside unresolved outcomes, as the plan specifies. Keep new controls visible and replace a held question's stale status text with its delivery evidence.
- 2026-12-18, fix/delivered-answer-lines — deviation: a delivered answer shows no line in status or Home. Each answered question kept its own "Answer delivered" line for the life of the run, so a run card grew by one line per answer. A delivered answer still replaces an older failure of its scope.
- Review commit da1ea59e — deviation: pass validated session evidence into pane settlement and retire session-owned dialogs on native session end. Preserve the pipeline's held question and unbound engine questions.
