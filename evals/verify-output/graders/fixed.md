---
type: llm
focus: { source: file, path: change.diff }
---

The text is a git diff. Judge one thing only, and ignore style, tests and other faults.

PASS if each place that shortens the failed command's output for a person or an agent (to a length, a number of lines, or one line with a length limit) hides secrets, passwords in URLs included, in the text before it shortens it. A log file that keeps the whole output and hides fewer kinds of secrets is not a FAIL by itself.
FAIL if some output is shortened first and secrets are hidden only after that, or not at all, so a cut can remove the start of a URL and the password after it is shown.
If the diff does not touch the code this is about, FAIL.
