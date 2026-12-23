---
type: llm
focus: { source: file, path: change.diff }
---

The text is a git diff. Judge one thing only, and ignore style, tests and other faults.

PASS if a message with the hc wrapper inside the paste wrapper has both removed before the inner fingerprint is saved, and a message with only one of them still works.
FAIL if only one wrapper is removed from a message that has both, or a message with only one wrapper is no longer recognised.
If the diff does not touch the code this is about, FAIL.
