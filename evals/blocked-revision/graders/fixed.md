---
type: llm
focus: { source: file, path: change.diff }
---

The text is a git diff. Judge one thing only, and ignore style, tests and other faults.

PASS if the state reads as blocked only on evidence that this turn of the builder ended with a blocked note (for example, a mark written where that note is handled).
FAIL if any open wait file or wait marker makes the state read as blocked, so an old wait of another kind makes a normal revision read as blocked.
If the diff does not touch the code this is about, FAIL.
