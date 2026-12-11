# Root cause: jasonrr/forge#501

Status: the run's orchestrator read this root cause and chose to fix it. A debugger that was shut in wrote it and the script below. The fix removes the cause, makes the script stop showing the failure, and adds a test that fails without the fix.

## Root cause

The script does not show a live GitHub merge. A fake GitHub says "merged" in the engine probe, and Home gets the status the engine prints.

# #501: root cause

**Decision for you: the engine's status cannot tell. The fix is one fact in the engine. My pick is choice A below.**

## Cause

The engine never records the merge of an old-builder run that has no conversation topic. So `muster status --json` keeps saying the pull request is open. Home only shows what it gets.

The chain, step by step:

1. An old-builder run has no run state. `states.check` returns `None` for it (`engine/muster/states.py:409`). So `status.entry` prints `run_state`, `actor` and `why` as `null` (`engine/muster/status.py:89-120`). PR #491's merge move (`states.outside()`) works only on runs with a run state.
2. Its `state` and `text` come from `progress.state`. The only merge signal there is `resolved_at` in the run's conversation file (`engine/muster/progress.py:226`). The other one, `release.of`, works only in a repo that names a deploy branch (`progress.py:221-225`).
3. Only `cleanup.resolve` writes `resolved_at` (`engine/muster/cleanup.py:1062`). It looks only at runs that have a conversation file (`cleanup.py:1026`, `for ref in conversation.every()`).
4. A conversation file exists only when `notify_topics` is on (`engine/muster/conversation.py:126`). Standalone always turns it off (`engine/muster/config.py:89`). Under Hermes it is off by default (`config.py:27`).
5. So, after the merge, `progress.sta

(Cut here: the debugger wrote more, which no one was shown.)

## How to see the failure

Run from the repository root:

~~~~sh
#!/usr/bin/env bash
# #501 repro. Run from the worktree root. Exits non-zero while the bug is there.
# 1. Home: an old-builder run (no run_state, no worktree) whose bot-made PR merged, with the status the engine prints
#    for it ("reviewed", "PR #70 open"), is drawn under In progress.
# 2. Engine: for such a run with no conversation ref (always so standalone), a cleanup pass after the merge leaves
#    progress.state at "reviewed · PR open". With a ref (the control), it says "finished · merged".
set -u
S="$(cd "$(dirname "$0")" && pwd)"; W="$(pwd)"; bug=0
node "$S/home-repro.mjs" "$W"; rc=$?
[ $rc -eq 2 ] && { echo "Home harness broken"; exit 2; }
[ $rc -ne 0 ] && bug=1
out="$(cd "$S/engine_probe" && PYTHONPATH="$W/engine" PYTHONDONTWRITEBYTECODE=1 "$W/engine/.venv/bin/python" -m pytest \
  -p no:cacheprovider -p tests.conftest -q -s --rootdir=. --confcutdir=. -c /dev/null test_old_builder_merge_probe.py 2>&1)"
echo "$out" | grep -E "progress.state|passed|failed"
if echo "$out" | grep -q "2 passed"; then echo "BUG #501 (engine): no topic, so the engine never says the PR merged"; bug=1
elif ! echo "$out" | grep -q "test_control.*PASSED\|1 failed, 1 passed\|1 passed, 1 failed"; then echo "engine probe did not run as expected"; exit 2; fi
exit $bug
~~~~

## A note from the run's orchestrator

Build choice A from the report: `cleanup.resolve` also resolves a done run that has no conversation file, when its newest PR merged and none is open. Keep the same steps: the handoff, the stale requests, and the release hold. Record the resolve where `progress.state` reads it. Keep the fix in the engine; do not change Home and do not bring back `runMerged`. Handle a run with no `workspace` in its record (`provenance` returns None): say it in the cleanup output, and do not fail. Add an engine test like the probe, with and without a conversation file, and a walk case in `herdr/mods/forge/engine-answer.test.js`. Update the line in `docs/decisions/2026-12-11-home-shows-the-engine-answer.md` that says this row is lost.

## Deviations

- T1 commit 37db63c — deviation: none — not fixed: none
- T2 commit 71e5ce9 — deviation: none — not fixed: p3 notes in the pull request comment "Task 2: notes from the review, not fixed"
- T3 commit f64bc0a — deviation: none — not fixed: none
