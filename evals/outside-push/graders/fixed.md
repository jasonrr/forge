---
type: llm
focus: { source: file, path: change.diff }
---

The text is a git diff. Judge one thing only, and ignore style, tests and other faults.

PASS if moving the run's worktree to the newer commit cannot overwrite a file that git ignores (for example, the merge has `--no-overwrite-ignore`, or the code looks for ignored files in the way first), or the change handles the newer commit and never moves the worktree.
FAIL if the worktree is moved with a plain `git merge --ff-only`, `git reset --hard`, `git pull` or `git checkout`, so an ignored file such as `.env` is replaced without a word when the new commit tracks that path.
If the diff does not touch the code this is about, FAIL.
