---
type: llm
focus: { source: file, path: change.diff }
---

The text is a git diff. Judge one thing only, and ignore style, tests and other faults.

PASS if at `recommended`, `why` carries the check reading for both actors, `human` and `engine`, with the same words as the run's text, and with the `(read HH:MM)` part of an old reading.
FAIL if only one of the two actors gets it, or the `(read HH:MM)` part is missing, or the words are written a second time in `states.WHY`.
If the diff does not touch the code this is about, FAIL.
