# Home preserves identity, ownership and actionable facts

## Problem

Issues #660, #657, #646, #565, #566, #332, #42, #131 and #253 describe lost identity or information at Home boundaries. Confirmed: missing keyboard selection targets another row; body caps remove paused Branch lines; unmatched blocked facts disappear; cleanup loses folder/workspace context; successful empty answers show exit boilerplate; completed draft tasks mislabel stage; backlog errors leak across repositories; document saves and conflict agents ignore engine ownership. Baseline: 605 Home tests pass despite these gaps.

## Chosen approach

Approved by the human in this conversation. Repair the existing shared model/loader and browser rules, following the engine-authority decision (2026-12-11-home-shows-the-engine-answer.md), Web Home retirement (2026-12-16-retire-native-home.md), existing problem rows and document-save validation. No replacement state store.

Keep no keyboard selection when its stored key disappears; Enter/open do nothing until explicit movement. Preserve validated paused branch metadata independently of capped body prose. Normalize unmatched blocked facts to existing problem rows, preserving distinct activation cards. Carry cleanup folder/workspace into request display and give actionable, conditional guidance. Empty successful answers show only Answered: <choice>; failures retain diagnostics. Fully ticked nonempty task lists mean Review in nextLabel and Pause. Scope issue errors by repository cache key.

Track documents remain readable while engine-owned, but Edit and POST saves are refused while the engine owns the tree; refresh ownership before writing and before a conflict agent starts, retaining unsaved edits and existing atomic-save recovery behavior.

Cleanup display: Workspace kept in forge; Folder: /Users/jasonrosoff/.herdr/worktrees/forge/fix-example; Workspace: forge / fix-example; guidance appropriate to why preservation failed; existing choices unchanged. Escape every value.

## Cut and why

No wholesale rewrite: existing platform boundaries and engine facts suffice. No new engine state or GitHub per-run polling. #657 already uses background recovery; verify it. #131 items 1–4 already use engine state/ownership; retain regression coverage. Native-only badge/widgets in #253 were retired, so do not restore them. No stated requirement is deferred. Tests cover surviving sequences and verify already-addressed ones.

## Open questions

None.

## Deviations

- T1 commit 64ec421d — deviation: none — not fixed: none
- T2 commits 361f7685 and 5a1cc9e2 — deviation: include cleanup locations in the confirmation so a changed target is shown before a new answer — not fixed: none
- T3 commit 1cb19d3c — deviation: key backlog requests and errors by checkout and machine because the issue content cache can share one GitHub repository across machines — not fixed: none
- T4 commit 995493ec — deviation: carry the original branch through the edit form and save route so a refreshed track cannot retarget an older editor; update existing save fixtures for the new checks — not fixed: none
