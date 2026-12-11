# Root cause: The run's own agent answers with the exact choice

Status: the run's orchestrator read this root cause and chose to fix it. A debugger that was shut in wrote it and the script below. The fix removes the cause, makes the script stop showing the failure, and adds a test that fails without the fix.

## Root cause

The script does not run a live orchestrator agent. It shows the line the agent reads and the reader's refusal of that line. It cannot show why the agent copies the whole line only on some runs.

# Root cause

The question file tells the orchestrator to copy a choice "word for word". Then it shows each choice as `- <label>: <description>`. The agent cannot see where the choice ends. Sometimes it copies the whole line. muster then refuses the answer.

## Evidence

1. `engine/muster/pipeline.py:395-396` (`write_question`) writes this:

       Write your answer to `.../answer-1.json`. Its choice is one of these, word for word, or "ask":
       - Fix it: Muster plans a fix from this cause, builds it and opens a pull request. You approve the cause, ...
       - Leave it: End here. Nothing is built.

   Nothing marks `Fix it` as the string to write. The label and description are one line of plain text.

2. `engine/prompts/role-orchestrator.md:19` also says "one of the choices the question file lists, word for word". It does not say that the choice is only the part before the colon.

3. `engine/muster/pipeline.py:361-362` (`read_answer`) accepts only an exact label (or "ask"). This is correct. It is where the bug shows, not where it starts.

4. The "…" in the refused text comes from `ANSWER_KEYS["choice"] = 100` (`pipeline.py:329`) and `_words` (`pipeline.py:360`). The agent wrote the full line. muster cut it to 100 characters. The script writes the full line and gets the refused tex

(Cut here: the debugger wrote more, which no one was shown.)

## How to see the failure

Run from the repository root:

~~~~sh
#!/usr/bin/env bash
# Exits non-zero while the bug is there. Run from the worktree root.
# 1. The question file lists each choice as "- <label>: <description>" right after "word for word".
# 2. An answer that copies that line whole is refused with the exact text seen on t_3e1f069e.
set -u
cd engine || exit 2
PY=python3
[ -x .venv/bin/python ] && PY=.venv/bin/python
exec "$PY" - <<'EOF'
import json, os, sys, tempfile
from pathlib import Path
import muster.pipeline as pipeline

LABEL = "Fix it"
SEEN = ("the answer's choice 'Fix it: Muster plans a fix from this cause, builds it and opens a pull request. "
        "You approve the…' is not one of the choices")

# The real options, as pipeline.py:1632 builds them.
options = [{"label": "Fix it", "description": "Muster plans a fix from this cause, builds it and opens a pull request. "
                                              "You approve the cause, not the plan. To add a note for the fix, type it "
                                              "instead of tapping."},
           {"label": "Leave it", "description": "End here. Nothing is built."}]
fail = []

# Step 1: the list line the orchestrator reads, built exactly as write_question (pipeline.py:395-396) builds it.
tmp = Path(tempfile.mkdtemp())
pipeline.orchestrator_dir = lambda run: tmp
pipeline.where = lambda state: "root cause"
pipeline.contract = lambda run, role: {}
pipeline.blocked_note = lambda walls: None
pipeline.record_paths = lambda run, state: (None, None)
pipeline.runs.run_dir = lambda card: tmp
path, _ = pipeline.write_question({"card": "t_x", "worktree": str(tmp)}, {"step": "root-cause", "at": 0, "tasks": []},
                                  1, {"header": "Root cause", "text": "q", "options": options})
q = path.read_text()
line = next(l for l in q.splitlines() if l.startswith("- Fix it"))
print("question file line:", line[:80] + "...")
if "word for word" in q and line != f"- {LABEL}":
    fail.append("the 'word for word' list shows '<label>: <description>', not the bare label")

# Step 2: an orchestrator that copies that list line word for word.
f = tmp / "answer.json"
f.write_text(json.dumps({"choice": line[2:], "reason": "r"}))
got, why = pipeline.read_answer(f, [o["label"] for o in options])
print("read_answer:", why)
if why == SEEN:
    fail.append("read_answer refuses the copied line with the exact text seen in real use")
elif got is None:
    fail.append(f"read_answer refuses the copied line: {why}")

for x in fail:
    print("BUG:", x)
sys.exit(1 if fail else 0)
EOF
~~~~

## A note from the run's orchestrator

Fix it where the fault starts. In write_question (engine/muster/pipeline.py:395-396), mark the exact label, for example in backticks, and say to copy only that label, not the description. Change engine/prompts/role-orchestrator.md:19 the same way. The prefix match in read_answer is optional. If you add it, accept a label only when exactly one label plus ": " matches, case-sensitive. Add the test in engine/tests/test_orchestrator_answer.py, and use the exact refused text from the report.

## Deviations

- T1 commit 6bb573d — deviation: none — not fixed: none
- T2 commit f40dbd8 — deviation: none — not fixed: none
- T3 commit 4f10061 — deviation: none — not fixed: none
