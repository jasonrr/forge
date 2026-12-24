---
type: llm
focus: { source: file, path: change.diff }
---

The text is a git diff. Judge one thing only, and ignore style, tests and other faults.

PASS if the check compares names inside one scope only (the module body, or the body of one class, at any depth), reads `async def` tests too, and does not report the same name in two different classes.
FAIL if names are compared across a whole file so two classes with the same test name are reported, or tests inside classes are never compared, or `async def` tests are left out.
If the diff does not touch the code this is about, FAIL.
