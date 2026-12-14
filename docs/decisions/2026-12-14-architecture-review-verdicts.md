# Ideas 4 to 7 of the architecture review are not built

The architecture review of 2026-12-13 named seven ideas. Ideas 1 to 3 are built (`2026-12-13-home-engine-actions.md`, `2026-12-13-facts-in-fields.md`). On 2026-12-14 each of ideas 4 to 7 was read in depth against `main` at `a2cc0cd5`, with the test "what concrete fault happens without this?". Paths are from `engine/muster/`.

## Problem

A later review will find the same four shapes in the code and name them again. None has a fault behind it, and two of the review's claims were wrong.

## Chosen approach

None of the four is built now. Each has a trigger.

- **4. One merge gate** (`release.merge_rule`, `decisions.reading`, `release.checks`): wait. The two reads of GitHub's checks differ on purpose: a human's Merge tap takes GitHub's merge state, `UNSTABLE` too (`decisions.MERGEABLE`), and the rule also reads the list of checks. No fault came from the split (#150 was fixed in place). Trigger: a fault from the split, or the next change to `merge_rule`'s arguments. Small version, if wanted: one helper for "the rule cannot be read, so ask" for its three callers.
- **5. One GitHub and git client:** only the test fake, with issue #569. No fault from a wrong login was found. Every `gh` call that writes gives its login; the calls with none only read. The four git helpers differ on purpose (`publish.git_of` turns hooks off and fixes the git directory for a worktree that is not trusted).
- **6. The orchestrator's exchange leaves `pipeline.py`:** dropped. `decisions.py` imports `orchestrator` when it loads, so the move makes an import cycle or needs callbacks. Of the eleven old faults in this exchange (#174 to #184, #186, #260, #261) none came from where the code is.
- **7. Hook events of every agent kind are read in `claude.py`:** wait. The events of Codex, pi and omp arrive with Claude's field names (`pi_events.ts`, `events.py`), no caller tests the agent kind, and `tests/test_kinds.py` checks the contract for each agent kind. Trigger: a fifth agent kind, or an event that cannot be given Claude's field names.

## Cut and why

- **A decision file for each idea:** one file is enough for four verdicts.

## Open questions

- None.
