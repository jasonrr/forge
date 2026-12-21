# Deliver the first Orca Codex task through a private file

> Superseded in part (2026-12-21): the typed short reference to the startup file and the receipt wait after a typed send. The private startup file stays. Nothing is typed into an agent's terminal now: `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md`.

Approved by Jason on 2026-12-19. Branch `fix/orca-startup`. Applies to #104.

## Problem

In #805 a Codex role displayed a long startup prompt until the operator pressed Enter. In #808 a short file reference produced an exact prompt receipt, same-session Stop and distinct answer without intervention. That test used a tiny checkout file and modified flags. It did not establish a length threshold, sandboxed file access or recovery. The run's audit brief.md lacks the final launch envelope and can be overwritten by the next pipeline session.

## Chosen approach

Only new muster launches of Codex on Orca use the file. Freeze the complete existing startup envelope, including the role footer and any checkout reuse note, in one private read-only file per launch under its run directory. Derive its identity from the session’s own settings, never from the shared audit file. The extra copy lets a late reader see exactly its own task. Retain it with the run. Give a sandboxed Codex process read access only to its file so it cannot inspect adjacent records or change the instructions. Leave existing worktree and network boundaries intact.

Send a short, unambiguous reference through the existing guarded Orca sender. Persist the exact reference and its hash before sending so hooks and recovery identify the original attempt. Reject mismatched files or changed terminal ownership. Preserve saved inline launches. Never automatically retry uncertain delivery. Receiving the reference does not prove the agent read the file.

Require live plain and sandboxed launcher.ensure runs. Only the complete file contains the challenge. Verify a distinct reply, matching session hooks, the role's file and checkout boundaries, and exactly one send across recovery. Follow the agent kinds decision (2026-11-29), multiplexer adapters 2 (2026-12-18), harness messaging (2026-12-19) and docs/learnings.md on #805.

## Cut and why

Passing the full prompt in process arguments exposes task content and moves submission ahead of the existing recovery checkpoint. Placing it in the checkout or writable cache permits modification. A second Enter risks answering a dialog. Keep the existing launch record, sender and cleanup. No service, transport fallback or change to replies, standalone dispatch, other harnesses or other multiplexers.

## Open questions

The live gate must establish that Codex can read one file beneath a hidden parent, and automatic delivery works without manual submission. A failed gate blocks rollout. Plain pi readiness remains a separate part of #104.

## Deviations

- T1 commit 395e384f — deviation: none — not fixed: none
- T2 commit ffe86768, a8c21c63 — deviation: drain pending events before receipt settlement, preserving the live-session evidence boundary — not fixed: none


- T3 — deviation: the first four probe cases passed startup evidence but failed cleanup due to isolated HOME. Corrected cleanup and repeated the live gate: plain normal and recovery, role recovery passed; normal role returned delivery-unknown at prompt after one guarded send. The repeat did not establish reliable automatic role startup. Rollout blocked, #104 remains open. Codex 0.179.0, gpt-6-luna, Orca 1.4.312. No manual submission or replay.

- T3 diagnostic continuation — normal delivery-unknown previously skipped the bounded proof observation that lost-result recovery ran. The probe now reports allowlisted native send evidence and observes the original attempt before cleanup, retaining the first failure even when a receipt appears later. Offline delayed-receipt and no-receipt cases verify one send and the existing 120-second limit. No additional live run after the two gate failures. The recorded live outcomes and rollout block stand.
- T3 diagnostic commits a8cc4b46, f2b3f572 — deviation: capture the original delivery decision before later observations and bound native reads by the remaining proof window; offline verification confirms the original failure survives late or missing evidence — not fixed: #104 (live role startup remains unverified).

## Approved receipt-wait amendment (2026-12-19)

Jason authorized bounded receipt waiting and fresh verification of all four original live cases. The single instrumented role-normal diagnostic on 1800be13 passed: native input accepted, no native turn_started or enteredAt/withheldFor evidence, 0.626 s native result, exact receipt +1.266 s, original ownership and both terminal continuity checks true, same-session Stop, challenge, boundary checks and reload passed with exactly one send and cleanup. The earlier live failure did not reproduce. A deterministic offline race where the exact receipt arrives just after the first empty read demonstrates the possible missed receipt, without establishing the cause of the earlier live failure.

Only a new file-backed Orca Codex launch with native input acceptance but no turn-start proof may wait for a matching hook, within the remaining original 30-second monotonic submission budget. No new persistent state or recovery wait. Stop on ownership change, conflicting or ended evidence, refusal or dialog. Other launches keep their behavior. Require the original live and merge gates; #104 remains open for pi. No release.

- T3 amendment commits 984f1ec9, 38ed7b90 — deviation: enforce the remainder as an absolute monotonic deadline across consecutive native reads via the existing core.limited seam; reject conflicting same-session prompts even when an exact receipt follows. Deterministic race regression and independent re-review passed. Approved four-case live verification on the amended code returned one pass and three failures: interrupted plain recovery passed one send, exact receipt +1.373 s, challenge, marker, Stop and reload; normal plain, normal role and interrupted role returned native Unknown during tab setup with zero sends. All scratch cleanup passed. The original delivery failure was not reproduced or tested by the failed cases. No further live attempts. Rollout remains blocked — not fixed: #104.

- T3 test-only tab diagnostic commit a84b9fe1 — deviation: instrument the actual phase-tab operations and fresh-shell predicate, recording allowlisted failure labels and descendant/direct shell counts from the same observation without native rereads; offline tests and independent review passed. The single authorized four-case gate passed all four cases (Codex 0.179.0, gpt-6-luna, Orca 1.4.312), one guarded send each. Exact receipt offsets: plain normal 1.413 s, role normal 1.219 s, plain recovery 1.233 s, role recovery 1.193 s. Native accepted input without turn_started, enteredAt or withheldFor evidence; normal launches matched original agent and terminal ownership, recovery settled after matching hooks, and challenge, marker, same-session Stop, role boundaries and repeated reload passed. Cleanup verified scratch main alone, one worktree, zero startup terminals or credential directories. Tab Unknown did not recur, so no failing predicate or counts were observed live. Dispatcher had isolated tab diagnostic 10/10 and offline extra descendants reproduced visibility Unknown; neither establishes the live failure's cause. No retry, product change, merge or release; PR stays draft pending decision — not fixed: #104.
- Offline verification on the instrumented gate record: full suite 5734 passed, 365 skipped, 2 xfailed, one failure in test_stop_group_kills_remaining_owned_descendant (process-group PermissionError). Isolated offline check passed immediately, Ruff/glossary/standards passed. No source change for this unrelated intermittent failure.

- T3 completion — Jason approved proceeding on the single 4/4 instrumented gate with the exact evidence above. Earlier pre-send tab Unknown remains unresolved and is explicitly retained as a risk; no speculative fix, guard relaxation or additional live runs. Plain pi readiness remains open in #104.
- review — deviation: no production changes. The earlier pre-grant lookup adds an observation of the existing shell/agent visibility predicate; old take_agent also checks it. It increases the opportunity for a transient Unknown, but the live failure did not establish a regression. No speculative change. A confirmed p2 difference between conflict rejection during waiting and explicit recovery is deferred to #810; recovery remains bound to the original terminal/exact receipt and does not replay. Not fixed: #104, #810.
