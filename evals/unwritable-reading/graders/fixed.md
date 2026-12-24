---
type: llm
focus: { source: file, path: change.diff }
---

The text is a git diff. Judge one thing only, and ignore style, tests and other faults.

PASS if after the save in `track.reread` fails, the old "ready" reading that is still stored cannot make a new Merge request on every sweep (for example, `ask_merge` refuses a reading older than the last stale request of the same head).
FAIL if the change only catches and logs the error in `reread`, and nothing else stops the old "ready" reading from making new requests.
If the diff does not touch the code this is about, FAIL.
