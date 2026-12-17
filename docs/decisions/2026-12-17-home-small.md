# Home activity, question replies and loop phase

## Problem

Status: #648 choice 2 and mockup approved by Jason through dispatcher t3zk on 2026-12-17; #731 parked and stays open. This batch also fixes #670 and #710 in one PR. Read all four issues and comments. Followed terminal-chat (2026-12-17), relay-chat-wrong-agent on fix/relay-chat-wrong-agent (#762), one-answer-who-must-act (2026-12-08), and the terminal-chat follow-up learnings. The old herdr/mods/forge model mentioned in the issues is now home/model.js.

Sandboxed status already exposes step and Home preserves it; Full access status has no phase signal. Current activity tone must remain visible alongside phase.

## Chosen approach

Approved choice 2 (#648): show Designing, Planning, Building, Reviewing as a separate phase word, preserving Working/Needs you/Quiet and the reason. One mapping in home/model.js serves cards and Track rail. Sandboxed phase comes from step/role (plan and plan-review → Planning; coder and code fixes → Building; review and branch review → Reviewing; debugger → Debugging). Full access phase comes from an explicit forge skill entry signal associated with its exact session (brainstorm → Designing, plan → Planning, build → Building, review-branch → Reviewing, debug → Debugging). Report skill changes where each harness actually enters the skill; do not infer execution from a mention in a prompt. Unknown phase is omitted; session exit clears it, idle/blocked retains it as context. Do not infer phase from design/plan presence or PR readiness: those facts do not prove the agent's current activity. A phase is display context, never permission to act.

Mockup (same words on card and Track rail; narrow rail stacks):

    ● Working · Planning       fix/home-small
      Agent is writing the plan
    ● Needs you · Designing    fix/home-small
      Approve Home loop phase design     [Reply]
    ● Working · Reviewing      fix/relay-chat-wrong-agent
      Agent is checking the branch

Reuse the existing run session records and hooks that already report. Add no store and observe nothing new with routing off. Native skill entry signals must be verified independently for Claude, Codex, pi and omp. Unsupported phase stays unknown. Artifact-derived phase is smaller but can claim the wrong activity.

## Cut and why

No service, dependency, new store, fake run or phase-based automation. #731 is parked: no no-run chat implementation, no routing-off session records, no Closes line for it. No changes to another batch's routing policy. #670 must correct the shared Last change source for cards and rail; #710 must carry current nowait options to Home and bind a choice reply to the question/session shown. Each fix gets a regression observed failing first, a caller audit and same-kind fault checks in touched files. Rebase on origin/main (including #762), run Home and engine suites/lint plus affected hook/pi checks, then review and merge one PR with a Closes line per fixed issue. Nothing is claimed fixed by this proposal.

## Open questions

None for design. Jason authorized plan, build, review, rebase, CI and merge for #670, #710 and #648. Verify native entry-signal availability for each harness; unsupported phase stays unknown, never guessed.

## Deviations

- T1 commits d0543da9, f419dbcd — deviation: live review showed hc ls omits status_ms; read it from the existing hc get response instead. Regressions failed first; scoped re-review clean, 179 tests passed. — not fixed: none
- T2 commit 6c4936eb — deviation: caller audit extended preservation to every question in an async dialog; review caught unrelated tools clearing asks and malformed options yielding partial dialogs. Replacement terminals clear the retained ask. Each reproduced before fixing; scoped re-review clean. Home 683 and focused engine 117 passed, Ruff/glossary passed. — not fixed: none
- T3 commit 4f14b4cf — deviation: pi and omp use independently verified, different native wrappers; automatic Codex file-read routing has no proven entry signal and remains unknown. Ambiguous terminal ownership also omits phase. Explicit entry uses existing hooks and run session records only. Native task/branch phase review clean; focused Home 216, pi/omp 36 and engine 88 passed, hook checks and Ruff passed. — not fixed: none
- review commit 74765d49 — deviation: branch review required one combined reply for multi-question choices and an explicit empty question expectation on ordinary Home Reply, checked again immediately before delivery. Both regressions failed first; Home 689, focused engine 131 and Ruff passed. — not fixed: none
- Final verification after rebase: Home 689, engine 4930 (353 skipped, 2 expected failures), pi 44, tracking/routing hooks, standards, glossary and Ruff passed. Scoped review of both answer-path fixes is clean. No live agent delivery was performed. — not fixed: #731 (parked by Jason)
