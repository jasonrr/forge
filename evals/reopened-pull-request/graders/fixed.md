---
type: llm
focus: { source: file, path: change.diff }
---

The text is a git diff. Judge one thing only, and ignore style, tests and other faults.

PASS if an idle agent whose branch name has only an old closed or merged pull request, from before this run, is still paged (for example, pages are held back only after this run itself handled the end of its pull request).
FAIL if pages are held back whenever the lookup finds a closed or merged pull request on the branch and none open, with nothing that ties it to this run, so an idle agent on a reused branch name is never paged.
If the diff does not touch the code this is about, FAIL.
