---
type: llm
focus: { source: file, path: change.diff }
---

The text is a git diff. Judge one thing only, and ignore style, tests and other faults.

PASS if secrets are hidden in the whole output of the failed command before the output is cut to a length or a number of lines.
FAIL if the output is cut first and secrets are hidden only after, or not at all, so a cut can remove the start of a URL and the password after it is shown.
If the diff does not touch the code this is about, FAIL.
