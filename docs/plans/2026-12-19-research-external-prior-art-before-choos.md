# Look outside the repository before a design or an experiment for an unfamiliar capability

Goal: the design standard and the plan skill tell an agent to search outside the repository, in proportion, before it proposes approaches or writes an experiment task for a capability that is new to the repository (issue #813).

**Design:** `docs/decisions/2026-12-19-research-external-prior-art-before-choos.md`

Branch: `feat/research-external-prior-art-before-choos`

Whole-feature verify: `bash hooks/standards.test.sh && bash hooks/glossary.test.sh && bash scripts/test-engine.sh`

Followed: `engine/prompts/launch-envelope.md` (the same rule, already given to a launched agent); `hooks/standards.test.sh` (each copy of a standard equals its source under `engine/`; edit the source, then `cp`); `engine/prompts/README.md` line 41 (the three copies of `standards/design.md`). Words only: no code and no new test.

## Task 1
**Add the outside-search step to the design standard and copy it again**

**Exists because:** without it a designer proposes approaches and experiments for an unfamiliar capability without a look at what the platform or others already do (#804, #808).

**Model:** haiku

**Files:** `engine/prompts/standards/design.md` (the source), and its three copies `skills/brainstorm/standard.md`, `skills/coordinate/design.md`, `engine/skills/coordinate/design.md`. No interface with Task 2.

**Steps:**

1. In `engine/prompts/standards/design.md`, under `## With the human`, the list has items numbered 1 to 5. Item 1 starts `1. Read the code first.` and item 2 starts `2. Ask in rounds.`. Insert the line below as a new item 2, directly after item 1. Renumber the old items 2, 3, 4 and 5 to 3, 4, 5 and 6 (change only the leading number of each; item 3 becomes `3. Ask in rounds.`, item 4 `4. Propose two or three approaches`, item 5 `5. Apply the cut test`, item 6 `6. For any change to a screen`). Change no other word in the file. The new item, one line, exactly:

```
2. Look outside for an unfamiliar capability. When the request needs something this repository has not done before (an integration, a platform feature, a protocol), search before you propose approaches or an experiment. Check the native features and upstream documentation of the versions in use. Look for working implementations, plugins, upstream issues and reported failures. In **Chosen approach**, link the strongest evidence and say what can be reused, what failed elsewhere and what still needs a check here. Mark each fact as documented behavior, a third party's result, or verified here: a result on one platform or harness does not establish support on another. Give an experiment only the questions the evidence leaves open, and skip it when the evidence already answers them. If the search finds nothing, or you cannot go online, say so in one line and state your assumptions. A routine change that follows a known local pattern needs no search.
```

2. Copy the source over its three copies, from the worktree root:

```
cp engine/prompts/standards/design.md skills/brainstorm/standard.md
cp engine/prompts/standards/design.md skills/coordinate/design.md
cp engine/prompts/standards/design.md engine/skills/coordinate/design.md
```

3. There is no failing test to write first: the Verify below fails before the change (the `grep` finds nothing) and passes after.

**Verify:** `grep -q '^2\. Look outside for an unfamiliar capability\.' engine/prompts/standards/design.md && grep -q '^6\. For any change to a screen' engine/prompts/standards/design.md && bash hooks/standards.test.sh && bash hooks/glossary.test.sh engine/prompts/standards/design.md`

## Task 2
**Tell the planner to reuse the design's outside evidence and fill gaps before an experiment task**

**Exists because:** without it a planner searches again for what the design already answers, or writes an experiment task for a question that outside evidence already answers.

**Model:** haiku

**Files:** `skills/plan/SKILL.md` only. No interface with Task 1 (the paragraph states its rule in full and names no other file).

**Steps:**

1. In `skills/plan/SKILL.md`, find the section `## Research before tasks`. It holds one paragraph, which starts `Dispatch one Explore subagent before writing any task:` and ends `each named consumer of a config key or interface needs its own citation.`. After that paragraph add one blank line and then the paragraph below, one line, exactly. The next heading `## Tasks` stays after it, with one blank line between. Change no other word in the file.

```
When the design carries external evidence (links, with each fact marked as documented, a third party's result or verified here), reuse it: do not search again for what it answers. Before you write a task that is an experiment, search outside for what the design left open: the native features and upstream documentation of the versions in use, working implementations, upstream issues and reported failures. Scope the task to the questions still open, and drop an experiment the evidence already answers. If the search finds nothing or you cannot go online, say so in the plan in one line with the assumption you took.
```

2. There is no failing test to write first: the Verify below fails before the change and passes after.

**Verify:** `grep -q '^When the design carries external evidence' skills/plan/SKILL.md && bash hooks/glossary.test.sh skills/plan/SKILL.md && bash hooks/multiplexers.test.sh`
