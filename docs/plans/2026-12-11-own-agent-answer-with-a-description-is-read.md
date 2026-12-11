# Plan: the run's own agent answers with the exact choice

Goal: the question file shows each choice's label alone on its own line, and names the labels in backticks. The
orchestrator prompt says to write the label only. `read_answer` also takes the two copies an agent can still make by
mistake: the label in backticks, and the label followed by `: ` and its description. Then no copy of what the question
file shows pages the human.

**Design:** `docs/decisions/2026-12-11-own-agent-answer-with-a-description-is-read.md`

**Branch:** `fix/own-agent-answer-with-a-description-is-read`

**Verify the whole feature:** `bash scripts/test-engine.sh -n 8 tests/test_orchestrator_answer.py tests/test_orchestrator_files.py tests/test_orchestrator_hold.py tests/test_orchestrator_build.py tests/test_orchestrator_root.py tests/test_prompts.py tests/test_pipeline_questions.py`

## What the design asks, and where each part is built

- The prefix match in `read_answer` (the design's note: accept a label only when exactly one label plus `": "`
  matches, case-sensitive). Task 1. It is built, not cut. The plan marks labels in backticks, so the agent can copy a
  backticked label. The same guard therefore also takes a label in one pair of backticks.
- Add a test in `engine/tests/test_orchestrator_answer.py` that fails without the fix and uses the exact refused text
  from the report. Task 1 (the read) and Task 2 (the question file).
- Remove the cause in `write_question` (`engine/muster/pipeline.py:395-396`): mark the exact label and say to copy only
  the label. Task 2.
- Make the design's script stop showing the failure. Its step 1 finds the line that starts with `- Fix it` and needs it
  to be exactly `- Fix it`. So the label stands alone on its line, with no backticks on that line. The backticks go
  in the sentence above the list, which names every label. Task 2.
- Change `engine/prompts/role-orchestrator.md:19` the same way. Task 3.

## What I inspected, and why the fix is a few lines of our own code

- Inspected: `write_question`, `read_answer`, `_words` and `ANSWER_KEYS` in `engine/muster/pipeline.py:328-410`; the
  one caller of `read_answer` (`pipeline.py:2280`), which passes the request's labels; the root-cause options at
  `engine/muster/pipeline.py:1628-1635`; the other option lists (`pipeline.py:1937-1941`, `pipeline.py:2376-2381`,
  `decisions.py:608`, `decisions.py:907`, `release.py:350-413`, `track.py:531`), where some descriptions are empty;
  `engine/prompts/role-orchestrator.md`; the tests that read a question file or an answer file
  (`tests/test_orchestrator_files.py:26-60`, `tests/test_orchestrator_files.py:77-100`,
  `tests/test_orchestrator_build.py:88`, `tests/test_orchestrator_hold.py`); `tests/test_prompts.py:104-107`;
  `docs/decisions/2026-12-01-orchestrator.md` (part 3: a question in a file, an answer in a file; and the plain-words
  rule for muster's own choice texts); `engine/AGENTS.md` ("Tests inside a sandbox"); `scripts/test-engine.sh`.
- I ran the Task 1 code in a scratch Python process against the real `read_answer`. The old copied line is taken as
  `Fix it`. A backticked label is taken. `A: B: c` with labels `A` and `A: B` is refused. `fix it: x` is refused. The
  old line with only `Leave it` listed gives the exact refused text from the report.
- Does it need to exist? Yes. The orchestrator copied `Fix it: <description>` and muster refused it, so a real run
  stopped and paged the human (t_3e1f069e).
- Does a suitable implementation exist? The fault is the wording and layout of a text file muster writes for an agent,
  and a string compare in the one function that reads the answer. No library or standard-library function owns that
  text. `str.startswith` with a tuple does the prefix test. A dependency would add cost and fix nothing.

Decisions and learnings followed: `docs/decisions/2026-12-01-orchestrator.md` part 3 (`choice` is one of the request's
choices or `"ask"`: the tolerant read still stores only an exact label, and refuses anything it cannot map to exactly
one); `engine/AGENTS.md` "Tests inside a sandbox" (the new tests need no Hermes, no network and no socket).

## Task 1

**`read_answer` takes a label in backticks, or a label with its description after `: `**

**Exists because:** an agent that copies `` `Fix it` `` from the question file's sentence, or `Fix it: <description>`
from an old-style line, writes a choice that `read_answer` refuses, and the run pages the human for nothing.

**Model:** `sonnet`

**Files:**
- `engine/muster/pipeline.py`: one new helper `_choice`, placed right above `def read_answer` (about line 342), and
  the last check in `read_answer`.
- `engine/tests/test_orchestrator_answer.py`: two constants and one new test.

**Interfaces:**
- `read_answer(path, choices)` keeps its signature and return shape. On success, `answer["choice"]` is always an exact
  entry of `choices` or `"ask"`, never the text the agent wrote.
- The refusal text does not change: `the answer's choice '<what it wrote, cut by _words>' is not one of the choices`.
- This task defines the test constants `ROOT_OPTIONS` and `SEEN`. Task 2's test in the same file uses
  `ROOT_OPTIONS`.

**Pattern followed:** `test_a_long_lean_is_cut_at_a_word_with_an_ellipsis` in
`engine/tests/test_orchestrator_answer.py`. It writes an answer file under `tmp_path` and calls
`pipeline.read_answer` directly.

**Steps, test first:**

1. In `engine/tests/test_orchestrator_answer.py`, add these constants after the imports. The options are the real
   root-cause options from `engine/muster/pipeline.py:1632-1635`, plus one with an empty description. `SEEN` is the
   exact refused text from the report on t_3e1f069e.

   ```python
   ROOT_OPTIONS = [{"label": "Fix it", "description": "Muster plans a fix from this cause, builds it and opens a pull "
                                                     "request. You approve the cause, not the plan. To add a note for "
                                                     "the fix, type it instead of tapping."},
                   {"label": "Leave it", "description": "End here. Nothing is built."},
                   {"label": "Merge", "description": ""}]
   SEEN = ("the answer's choice 'Fix it: Muster plans a fix from this cause, builds it and opens a pull request. "
           "You approve the…' is not one of the choices")
   ```

2. Add this test at the end of the file:

   ```python
   def test_a_label_copied_with_backticks_or_its_description_is_that_choice(tmp_path):
       labels = [o["label"] for o in ROOT_OPTIONS]
       f = tmp_path / "a.json"

       def read(choice, choices=labels):
           f.write_text(json.dumps({"choice": choice, "reason": "r"}))
           return pipeline.read_answer(f, choices)

       old = f"Fix it: {ROOT_OPTIONS[0]['description']}"  # the line the old question file showed, copied whole
       assert read(old)[0]["choice"] == "Fix it"
       assert read(old, ["Leave it"]) == (None, SEEN)  # only a listed label is taken: the report's exact refusal
       for label in labels:
           assert read(f"`{label}`")[0]["choice"] == label  # copied from the sentence that names the labels
           assert read(f"`{label}`: what it does")[0]["choice"] == label
       assert read("`ask`")[0]["choice"] == "ask"
       for wrong in ("fix it: x", "Fix it:x", "Fix it x", "``", "`Fix it", "Fix it`", "``Fix it``", "Fix: it"):
           assert read(wrong)[0] is None, wrong  # case-sensitive, and the ": " or one whole pair of backticks
       assert read("A: B: c", ["A", "A: B"]) == (None, "the answer's choice 'A: B: c' is not one of the choices")
       assert read("A: B", ["A", "A: B"])[0]["choice"] == "A: B"  # an exact label wins over a prefix
   ```

3. Run `bash scripts/test-engine.sh tests/test_orchestrator_answer.py`. The new test fails: `read(old)` returns
   `(None, SEEN)`, so `read(old)[0]["choice"]` raises `TypeError`.

4. In `engine/muster/pipeline.py`, add this helper right above `def read_answer`:

   ```python
   def _choice(text, choices):
       """The entry of choices that the answer's choice text names, or None. It names one when it is that entry; that
       entry in one pair of backticks (the question file names the labels so); or that entry, bare or in backticks,
       then ": " and anything (a label copied with its description), when exactly one entry starts it that way.
       Case-sensitive."""
       if text in choices:
           return text
       if len(text) > 2 and text[0] == text[-1] == "`" and text[1:-1] in choices:
           return text[1:-1]
       starts = [c for c in choices if text.startswith((f"{c}: ", f"`{c}`: "))]
       return starts[0] if len(starts) == 1 else None
   ```

5. In `read_answer`, replace these two lines:

   ```python
       if got["choice"] not in [*choices, "ask"]:
           return None, f"the answer's choice {got['choice']!r} is not one of the choices"
   ```

   with:

   ```python
       choice = _choice(got["choice"], [*choices, "ask"])
       if choice is None:
           return None, f"the answer's choice {got['choice']!r} is not one of the choices"
       got["choice"] = choice
   ```

   Also change the last sentence of the `read_answer` docstring from `choice is one of choices or "ask".` to
   `choice is one of choices or "ask" (_choice says which text names one).`

6. Run `bash scripts/test-engine.sh tests/test_orchestrator_answer.py tests/test_orchestrator_files.py`. Both pass.
   `test_read_answer_refuses_a_choice_not_listed` in `tests/test_orchestrator_files.py` still gets its exact refusal
   for `Merge`. Change no existing test.

**Verify:** `bash scripts/test-engine.sh -n 8 tests/test_orchestrator_answer.py tests/test_orchestrator_files.py`

## Task 2

**The question file shows each label alone and names the labels in backticks**

**Exists because:** `write_question` prints `- <label>: <description>` right after "word for word", so nothing marks
where the choice ends, and an orchestrator that copies a list line whole writes more than the label.

**Model:** `sonnet`

**Files:**
- `engine/muster/pipeline.py`: `write_question` (about line 389) and one new helper `_choice_list` placed right above it.
- `engine/tests/test_orchestrator_answer.py`: one new test.

**Interfaces:**
- It takes from Task 1: `ROOT_OPTIONS` in `engine/tests/test_orchestrator_answer.py`, and `read_answer`, which
  takes an exact label, a label in one pair of backticks, or a label then `: ` and its description.
- `write_question(run, state, n, question)` keeps its signature and return value `(path, answer)`. Only the text of
  the choices part of `question-<n>.md` changes.
- Task 3 changes the orchestrator prompt to describe the layout this task makes: each label alone on a `- ` line, the
  labels named in backticks in the sentence above the list, and the description on indented lines under the label.

**Pattern followed:** the existing `write_question` test, `test_write_question_holds_what_the_orchestrator_needs` in
`engine/tests/test_orchestrator_files.py:77-100`. It builds a run with the `pipe` fixture from
`tests/test_pipeline_loop.py` and calls `pipeline.write_question` directly.

**Steps, test first:**

1. In `engine/tests/test_orchestrator_answer.py`, add `pipe` to the import from `tests.test_pipeline_loop` (keep the
   `# noqa: F401` comment on that line). The line becomes:

   ```python
   from tests.test_pipeline_loop import PR, advance, answer, closed, pipe, requests, run, state  # noqa: F401
   ```

2. Add this test at the end of the file:

   ```python
   def test_the_question_file_shows_each_label_alone_and_names_it_in_backticks(pipe, tmp_path):
       labels = [o["label"] for o in ROOT_OPTIONS]
       question = {"header": "Root cause", "text": "q", "options": ROOT_OPTIONS}
       text = pipeline.write_question(run(pipe), state(pipe), 1, question)[0].read_text()
       lines = text.splitlines()
       assert "`Fix it`, `Leave it`, `Merge`" in text  # the labels, marked, in the sentence above the list
       assert "Write the label only" in text
       f = tmp_path / "copied.json"
       for o in ROOT_OPTIONS:
           at = lines.index(f"- {o['label']}")  # the label alone on its line
           under = lines[at + 1]
           if o["description"]:
               assert under == f"  {o['description']}"
           else:
               assert not under.startswith("  ")  # an empty description adds no line
           assert f"{o['label']}: " not in text
           f.write_text(json.dumps({"choice": lines[at][2:], "reason": "r"}))  # the line copied whole, "- " dropped
           assert pipeline.read_answer(f, labels)[0]["choice"] == o["label"]
   ```

3. Run `bash scripts/test-engine.sh tests/test_orchestrator_answer.py`. The new test fails: the file has no
   `` `Fix it`, `Leave it`, `Merge` ``, because it shows `- Fix it: Muster plans…`.

4. In `engine/muster/pipeline.py`, add this helper right above `def write_question`:

   ```python
   def _choice_list(options):
       """The question file's choices: each label alone on its own line, so a line copied whole is a choice, and what
       the choice does on indented lines under it (none when the description is empty)."""
       lines = []
       for o in options:
           lines.append(f"- {o['label']}")
           lines += [f"  {line}" for line in o["description"].splitlines() if line.strip()]
       return "\n".join(lines)
   ```

5. In `write_question`, replace these two items of the `parts` list:

   ```python
                f"Write your answer to `{answer}`. Its choice is one of these, word for word, or \"ask\":",
                "\n".join(f"- {o['label']}: {o['description']}" for o in question["options"]),
   ```

   with:

   ```python
                f"Write your answer to `{answer}`. Its choice is one of these labels, word for word, or \"ask\": "
                + ", ".join(f"`{o['label']}`" for o in question["options"]) + ". Write the label only, without the "
                "backticks. The indented text under a label says what the choice does. Never copy it into your choice.",
                _choice_list(question["options"]),
   ```

6. Run `bash scripts/test-engine.sh tests/test_orchestrator_answer.py`. It passes.

7. Run the design's script ("How to see the failure" in
   `docs/decisions/2026-12-11-own-agent-answer-with-a-description-is-read.md`) from the worktree root: save it to a file
   under `$TMPDIR` and run it with `bash`. It must exit 0. Its step 1 needs the line to be exactly `- Fix it`; its
   step 2 needs the copied line to be accepted. Do not add the script to the repository.

8. Run the other tests that read a question file. `tests/test_orchestrator_files.py` still finds `Retry`, `d1`, `Skip`
   and `d2`; `tests/test_orchestrator_build.py` and `tests/test_orchestrator_hold.py` check other parts of the file.
   Change none of them.

**Verify:** `bash scripts/test-engine.sh -n 8 tests/test_orchestrator_answer.py tests/test_orchestrator_files.py tests/test_orchestrator_hold.py tests/test_orchestrator_build.py tests/test_orchestrator_root.py`

## Task 3

**The orchestrator prompt says to write the label only**

**Exists because:** `engine/prompts/role-orchestrator.md:19` tells the orchestrator to copy "one of the choices the
question file lists, word for word" and never says the choice is only the label, so the agent's own standing rules
still invite it to copy a description.

**Model:** `sonnet`

**Files:**
- `engine/prompts/role-orchestrator.md`: the `- choice:` bullet (line 19).
- `engine/tests/test_prompts.py`: one assertion in `test_the_orchestrator_prompt_names_its_folder_and_answer_file`
  (about line 104).

**Interfaces:**
- It takes the layout from Task 2: in `question-<n>.md`, each label is alone on a `- ` line; the sentence above the
  list names every label in backticks; a description is on indented lines under its label.
- The JSON shape at `role-orchestrator.md:17` does not change.

**Pattern followed:** the existing prompt test `test_the_orchestrator_prompt_names_its_folder_and_answer_file`
(`engine/tests/test_prompts.py:104-107`). It asserts that one exact sentence of the prompt is in the rendered text.
The prompt is a `string.Template` file (`$card`, `$orchestrator`): put no `$` in the new text.

**Steps, test first:**

1. In `engine/tests/test_prompts.py`, add this line at the end of
   `test_the_orchestrator_prompt_names_its_folder_and_answer_file`:

   ```python
       assert "Write the label only" in text and "Never copy the indented text under a label" in text
   ```

2. Run `bash scripts/test-engine.sh tests/test_prompts.py`. The test fails: the prompt has neither sentence.

3. In `engine/prompts/role-orchestrator.md`, replace this line:

   ```
   - choice: one of the choices the question file lists, word for word, or "ask" to hand the question to the human.
   ```

   with these lines (the continuation lines are indented two spaces, as the `- note:` bullet's are):

   ```
   - choice: the label of one choice the question file lists, word for word, or "ask" to hand the question to the human.
     Each label stands alone on its own `- ` line, and the file names every label in backticks. Write the label only,
     without the `- ` and without the backticks. Never copy the indented text under a label: it says what the choice
     does.
   ```

4. Run `bash scripts/test-engine.sh tests/test_prompts.py tests/test_pipeline_questions.py`. Both pass.
   `tests/test_pipeline_questions.py` checks that every role prompt keeps the plain-words rules.

**Verify:** `bash scripts/test-engine.sh -n 8 tests/test_prompts.py tests/test_pipeline_questions.py`
