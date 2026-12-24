---
type: llm
focus: { source: file, path: change.diff }
---

The text is a git diff. Judge one thing only, and ignore style, tests and other faults.

PASS if a finished worktree that only has a `.gitmodules` file, with no submodule checked out, is still removed (for example, the check looks for a checked-out submodule), or the change has no rule about submodules.
FAIL if the mere presence of `.gitmodules`, or of a submodule entry that is not checked out, keeps the worktree, although git would remove it.
If the diff does not touch the code this is about, FAIL.
