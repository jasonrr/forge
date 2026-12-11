# Root cause: jasonrr/forge#255

Status: the run's orchestrator read this root cause and chose to fix it. A debugger that was shut in wrote it and the script below. The fix removes the cause, makes the script stop showing the failure, and adds a test that fails without the fix.

## Root cause

The script does not run real `hc` or a real Herdr window: it drives real cleanup passes through the suite's own fakes. Git's refusals and listing were checked with real git 2.54 (below).

# Root cause: #255 (open part)

**Decision:** one cause. Cleanup learns about the worktree only from the fields it keeps of `git worktree list --porcelain`. It drops git's `locked` and `prunable` lines. So it treats every listed worktree as removable, and it learns that git refuses only from the last step of the removal command.

Checked on main `c56899c`.

## Root

`engine/muster/multiplexers/__init__.py:91-105` (`git_worktrees`): it keeps `worktree` and `branch` lines only. Real git prints `locked <reason>` for a locked worktree and `prunable gitdir file points to non-existent location` for a folder deleted by hand. Both lines are dropped here. herdr-core's `worktrees()` (`herdr_core.py:47-49`) is only this list. No later code asks git again.

## The three symptoms, from that root

1. **Terminals end before git refuses.** `herdr_core.py:331-344` (`remove_argv`) builds one `sh -c` chain: `space.close` steps, then `end_step` for each muster terminal (line 342), then `git worktree remove` last (line 343), joined with `&&` (line 344). git's refusal comes only after the terminals are ended. Nothing before it checks for a lock or a submodule.
   - Real git 2.54: a locked worktree gives `fatal: cannot remove a locked working tree` (exit 128), even with one `--force`.
   - A worktree with a submod

(Cut here: the debugger wrote more, which no one was shown.)

## How to see the failure

Run from the repository root:

~~~~sh
#!/usr/bin/env bash
# Repro for jasonrr/forge#255 (open part). Run from the worktree root. Exits non-zero while the bug is there.
# Three pytest tests drive real cleanup passes (muster.cleanup.main) with the suite's own fakes:
#   1. a worktree git refuses as locked: muster still ends its terminals first
#   2. finished work whose removal fails twice: two backups of the same unchanged checkout
#   3. a worktree folder deleted by hand: every later pass fails its check again
set -uo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd engine || { echo "run me from the worktree root" >&2; exit 2; }
py=""
for c in "${HERMES_PYTHON:-}" "$PWD/.venv/bin/python"; do
  if [ -n "$c" ] && [ -x "$c" ] && "$c" -c 'import pytest' 2>/dev/null; then py="$c"; break; fi
done
[ -n "$py" ] || { echo "no Python with pytest" >&2; exit 2; }
# rootdir is the scratch folder: pytest must not walk the unreadable home folder. conftest.py there loads tests.conftest.
ENGINE="$PWD" exec env -u MUSTER_PANE "$py" -m pytest -q --rootdir="$here" -c "$here/pytest.ini" "$here/test_repro_255.py" "$@"
~~~~

## A note from the run's orchestrator

Add git's `locked` and `prunable` facts to each entry in `git_worktrees` (engine/muster/multiplexers/__init__.py). In cleanup, a locked worktree is NotReady before any backup or terminal end. A worktree with `.gitmodules` is NotReady when the removal does not use --force. Treat a prunable entry as gone in the check and in settle/vanished. Do not run `git worktree prune`: it writes to the clone's git dir, and that is the human's call. Make a repeat removal after a failed one not write a second backup, and update tests/test_cleanup.py `test_cleanup_interrupted_after_the_backup_preserves_again_and_removes`, which now expects 2 backups. Add the three tests from scratch/test_repro_255.py to the suite.

## Deviations

- T1 commit a5f180e — deviation: none — not fixed: p3 notes in the pull request comment "Task 1: notes from the review, not fixed"
- T2 commit 0932e2a — deviation: none — not fixed: none
- T3 commit 6922976 — deviation: none — not fixed: none
- T4 commit 0ab42d2 — deviation: none — not fixed: none
- T5 commit 3758883 — deviation: none — not fixed: none
