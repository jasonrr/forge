# Brainstorm asks in rounds, with a recommended answer

Issue #345. Source of the ideas: the `grilling` skill of `mattpocock-skills` 1.3.1 (its `grill-me` only calls it).

## Problem

The design standard (`engine/prompts/standards/design.md`) says "Ask one question at a time". The human then waits one turn for each question, and must think of an answer with no proposal to react to. The standard also does not forbid a question the agent can answer by reading, and it lets a choice the agent made alone stay out of the file.

That last gap costs most before a Sandboxed run. There, a planner writes the plan from the design file alone, and it cannot ask. A choice nobody wrote down is a guess.

One file serves every place a design is written: `/forge:brainstorm` (before Full access work and before a Sandboxed run) and the coordinator (`design.md` beside the coordinate skill, and `muster:design` under Hermes, where the human answers in a chat channel). No role inside a run reads it. So one change to that file covers both kinds of work.

## Chosen approach

Change step 2 of **With the human** in `engine/prompts/standards/design.md` to:

> 2. Ask in rounds. A round holds every question you can ask now: each one whose answer does not depend on a question that is still open. Number the questions. Give each one concrete options when the choice is discrete, and the answer you recommend, worded so that "yes" takes it. A question that depends on an open one waits for a later round. Never ask the human for a fact you can find yourself, in the code, the records or with a tool: find it, and ask the rest of the round while you look. Stop asking when the next answer would not change the design.

Add one sentence to **The file**, after "the file must stand alone":

> A choice you made without asking is written in **Chosen approach** as a choice, so the human approves it and the next agent does not guess it.

In `engine/__init__.py`, the description of the `design` skill says "one question at a time": it becomes "questions in rounds with a recommended answer".

Then copy the file again to `skills/brainstorm/standard.md`, `skills/coordinate/design.md` and `engine/skills/coordinate/design.md` (`bash hooks/standards.test.sh` fails until it is done).

In `skills/brainstorm/SKILL.md`, the sentence "Ask with AskUserQuestion when available." becomes: "Ask a round with AskUserQuestion when available: it takes four questions in a call, so a longer round takes more calls, and the answer you recommend is the first option."

Where there is no dialog (the coordinator in a chat channel, Codex, pi), the numbered round is plain text, and the human can answer "yes" or "1 yes, 2 the second".

The mode does not change this. A design question is the human's at `ask`, `auto` and `yolo`.

Test: `bash hooks/standards.test.sh`, `bash hooks/glossary.test.sh`, `bash hooks/multiplexers.test.sh`. The engine suite runs, because a file under `engine/` changes. The text is prose, so one live brainstorm is the proof that an agent obeys it.

## Cut and why

- **A separate grill skill.** Brainstorm already is the interview. A second skill is a second place to keep in step.
- **The words "design tree" and "frontier", and the emoji format.** The rule works without new words in `GLOSSARY.md`.
- **"Relentless", and "done when no branch is left".** They fight the goal "a design the size of the problem". The stop rule stays as it is.
- **`grill-with-docs` (a glossary and decision records written during the interview).** The design file and `GLOSSARY.md` already have owners.
- **A change to the planner or to any role prompt.** No role reads the design standard. The one new sentence in **The file** is what reaches a Sandboxed run.

- **The old builder's prompt (`engine/prompts/builder-workflow.md`).** It also says "Ask one question at a time". It does not read the design standard, its golden files pin its text, and phase 8 deletes it.

## Open questions

- None.

## Deviations
- T1 commit 89874ea — deviation: none — not fixed: none
- T2 commit 2b50154 — deviation: none — not fixed: none
