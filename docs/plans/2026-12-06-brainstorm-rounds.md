# Brainstorm asks in rounds, with a recommended answer

Goal: the design standard tells an agent to ask its questions in numbered rounds, each with a recommended answer, to find facts itself, and to write each choice it made alone into the design file. Issue #345.

**Design:** `docs/decisions/2026-12-06-brainstorm-rounds.md`

Branch: `feat/add-useful-ideas-from-grill-me-matt-poco` (it exists; the build works in this worktree).

Verify the whole feature: `bash hooks/standards.test.sh && bash hooks/glossary.test.sh && bash hooks/multiplexers.test.sh && bash scripts/test-engine.sh`

Followed: `docs/decisions/2026-11-29-symlink-proof.md` (a shared standard has one source under `engine/` and copies made with `cp`; `hooks/standards.test.sh` holds them equal). `engine/prompts/README.md` (the inventory row for `standards/design.md` names its three copies). All paths are relative to the repository root. Change only the text each task names. Never run pytest from the repository root.

## Task 1
**The design standard asks in rounds**

**Exists because:** the standard says "Ask one question at a time" and lets a choice the agent made alone stay out of the design file, so a Sandboxed planner guesses it.

**Model:** haiku

**Files:** `engine/prompts/standards/design.md` (the source), its three copies `skills/brainstorm/standard.md`, `skills/coordinate/design.md`, `engine/skills/coordinate/design.md`, and `engine/__init__.py`. No interface to Task 2.

**Steps:**

1. Run `grep -q 'Ask in rounds' engine/prompts/standards/design.md`. It exits 1 now: that is the failing check.
2. In `engine/prompts/standards/design.md`, replace the whole line that starts `2. Ask one question at a time` with this one line:

   ```
   2. Ask in rounds. A round holds every question you can ask now: each one whose answer does not depend on a question that is still open. Number the questions. Give each one concrete options when the choice is discrete, and the answer you recommend, worded so that "yes" takes it. A question that depends on an open one waits for a later round. Never ask the human for a fact you can find yourself, in the code, the records or with a tool: find it, and ask the rest of the round while you look. Stop asking when the next answer would not change the design.
   ```

3. In the same file, the paragraph under `## The file` ends with the sentence "The next agent starts from this file and saw none of the conversation, so the file must stand alone." Add one space and this sentence after it, on the same line:

   ```
   A choice you made without asking is written in **Chosen approach** as a choice, so the human approves it and the next agent does not guess it.
   ```

4. In `engine/__init__.py`, in the `description=` string of the `ctx.register_skill("design", ...)` call, replace the words `one question at a time` with `questions in rounds with a recommended answer`. Change nothing else on that line.
5. Run these three copies:

   ```bash
   cp engine/prompts/standards/design.md skills/brainstorm/standard.md
   cp engine/prompts/standards/design.md skills/coordinate/design.md
   [ -L engine/skills/coordinate/design.md ] || cp engine/prompts/standards/design.md engine/skills/coordinate/design.md
   ```

   The third file may be a link to the source. Then it needs no copy, and it must stay a link.

**Verify:** `bash hooks/standards.test.sh && grep -q 'Ask in rounds' skills/brainstorm/standard.md && grep -q 'questions in rounds' engine/__init__.py && bash hooks/glossary.test.sh`

## Task 2
**The brainstorm skill asks a round with the dialog**

**Exists because:** the skill says "Ask with AskUserQuestion when available", which does not say how a round of several questions fits the dialog (four questions in a call) or where the recommended answer goes.

**Model:** haiku

**Files:** `skills/brainstorm/SKILL.md` only. No interface to Task 1.

**Steps:**

1. Run `grep -q 'Ask a round with AskUserQuestion' skills/brainstorm/SKILL.md`. It exits 1 now: that is the failing check.
2. In `skills/brainstorm/SKILL.md`, under `## Process`, replace the sentence `Ask with AskUserQuestion when available.` with this sentence:

   ```
   Ask a round with AskUserQuestion when available: it takes four questions in a call, so a longer round takes more calls, and the answer you recommend is the first option.
   ```

   Leave every other `AskUserQuestion` in the file as it is (the one under `## Starting a run` stays).

**Verify:** `grep -q 'Ask a round with AskUserQuestion when available: it takes four questions in a call' skills/brainstorm/SKILL.md && bash hooks/multiplexers.test.sh && bash hooks/glossary.test.sh`

## Not in this plan

- `engine/prompts/builder-workflow.md` and its golden files: the old builder's prompt keeps its text.
- A new skill, new words in `GLOSSARY.md`, or any role prompt.
