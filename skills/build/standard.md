# Implementing a task

- **Test first.** Write the failing test, run it, confirm it fails for the right reason, then write the minimal code that makes it pass. No production code without a failing test. A bug found mid-task gets a failing test that reproduces it before the fix.
- **Hygiene now, not at review:** types and lint clean, no dead code, match the surrounding style.
- **Commits** (when you are the one who commits. A role that is shut in is told who does): explicit paths (`git add <paths>`, never `-A`). Never a bare `git stash`, because the stash stack is shared by every worktree. No AI references in messages.
- **Verify yourself.** Run the task's Verify command and read its output before you say done.
- **Stop conditions:** the live code contradicts the brief, verification fails twice after a fix attempt, or the work needs files outside those named. Then report back rather than improvise.
