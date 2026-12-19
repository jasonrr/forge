# Look outside the repository before a design or an experiment for an unfamiliar capability

Issue: #813.

## Problem

`skills/plan/SKILL.md` (`## Research before tasks`) sends the planner to patterns and past failures inside the repository. The design standard (`engine/prompts/standards/design.md`) sends the designer to the code, `docs/learnings.md` and `docs/decisions/`. Neither looks outside. For a capability that is new to the repository, what others already built or documented can change which approaches are worth a test.

This cost time in #804 (tmux report delivery) and #808 (the messaging experiments). Later reading found Agent Berth on the Codex thread queue, Claude Code's documented session inbox, and a live report of idle omp sessions woken by an extension. Found first, these would have cut the experiments down to the questions only Forge can answer.

Followed: `engine/prompts/launch-envelope.md` already tells a launched agent to research external prior art in proportion. This design gives the same rule to the design standard and the plan skill, which the envelope does not reach in a conversation.

## Chosen approach

Words only, in two files. No code, no new file section, no new test.

1. **`engine/prompts/standards/design.md`**, a new step 2 under `## With the human`, between "Read the code first" and "Ask in rounds" (the later steps move down by one):

   > Look outside for an unfamiliar capability. When the request needs something this repository has not done before (an integration, a platform feature, a protocol), search before you propose approaches or an experiment. Check the native features and upstream documentation of the versions in use. Look for working implementations, plugins, upstream issues and reported failures. In the design's chosen approach, link the strongest evidence and say what can be reused, what failed elsewhere and what still needs a check here. Mark each fact as documented behavior, a third party's result, or verified here: a result on one platform or harness does not establish support on another. Give an experiment only the questions the evidence leaves open, and skip it when the evidence already answers them. If the search finds nothing, or you cannot go online, say so in one line and state your assumptions. A routine change that follows a known local pattern needs no search.

   Then copy the file again to its three copies that `hooks/standards.test.sh` names: `skills/brainstorm/standard.md`, `skills/coordinate/design.md`, `engine/skills/coordinate/design.md`.

   An agent that cannot go online (a Sandboxed planner, for one) takes the "cannot go online" sentence as its path.

2. **`skills/plan/SKILL.md`**, one paragraph added at the end of `## Research before tasks`:

   > When the design carries external evidence (links, with each fact marked as documented, a third party's result or verified here), reuse it: do not search again for what it answers, or for what it says it searched and did not find. Before you write a task that is an experiment, search outside for what the design left open: the native features and upstream documentation of the versions in use, working implementations, upstream issues and reported failures. Mark each fact you add the same way. Scope the task to the questions still open, and drop an experiment the evidence already answers. If the search finds nothing or you cannot go online, say so in the plan in one line with the assumption you took.

Done when: both texts are in, `bash hooks/standards.test.sh` and `bash hooks/glossary.test.sh` pass, and `bash scripts/test-engine.sh` passes (the change touches `engine/`).

## Cut and why

- A fifth design section ("Prior art"). The evidence goes in **Chosen approach**. A fifth section would need a change to every reader of the four sections, and breaks nothing if absent.
- A test that greps for the new words. `hooks/standards.test.sh` already holds the copies equal. A grep for prose proves nothing about behavior.
- A fixed search checklist, a time limit or a required tool. "Proportional" is the issue's own rule, and the harnesses have different search tools.
- The same rule in `/forge:debug`. The issue names design and planning only. A bug's cause is in this repository.

## Open questions

None.

## Deviations

- T1 commit c9106b3e — deviation: no reviewer for the task alone; the text is a copy of the plan and the branch review reads it — not fixed: none
- T2 commit 49976e0d — deviation: no reviewer for the task alone; the text is a copy of the plan and the branch review reads it — not fixed: none
- review commit 79fa657f — deviation: the plan-skill paragraph also says not to repeat a search the design recorded as empty, and to mark each added fact; two p3 review findings — not fixed: none
- review commit 2212b398 — deviation: the new step names the chosen approach in plain words, not bold: `tests/test_prompts.py` finds the four section names by their first bold use, and a bold name above the list broke their order — not fixed: none
