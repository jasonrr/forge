# Root cause: A blocked small job moves to asking

Status: the human read this root cause and chose to fix it. A debugger that was shut in wrote it and the script below. The fix removes the cause, makes the script stop showing the failure, and adds a test that fails without the fix.

## Root cause

# Root cause: a role run's waits open and close with no `states.move`

**Decision:** Fix three paths in `engine/muster/adhoc.py` together. Fixing only the idle page moves the run problem to the answer.

`repro.sh` runs the real flush in the test world (the fake board and fake herdr). It does not run against a live Hermes board or a live agent.

## What happens

1. A role run never gets a stored state at launch. `adhoc.py:918` calls `states.start` only for a pipeline (`steps is None` for a role run). `adhoc.py:925-928` moves `launching > working` only for a pipeline.
2. So the first flush adopts it. `runs.py:370` calls `states.adopt`, and `states.py:900` writes `{"name": "working", "count": 0}`. This is the count of 0 seen on t_d17d8979. Adopt exists for runs that were live at the deploy, not for new runs.
3. The coder writes `BLOCKED.md` and goes idle. After 10 minutes `adhoc.reconcile` queues an `idle` event (`adhoc.py:352-354`).
4. `adhoc.deliver` gets it. `finish()` returns "the coder is blocked: ..." (`adhoc.py:615`). Then **`adhoc.py:293-294` calls `events.open_wait(...)` directly**. There is no `events.moved(card, ("working",), "asking", ..., ["open_wait"])`.
5. The wait marker now exists, so `facts()` reads `ask = "human"` (`states.py:207`). The records read `asking`, but the stored state is still `working`. `states.settle` records `differs: stored working, read asking` (`states.py:806-810`).

The `session-end` branch just below (`adhoc.py:298-302`) shows the right pat

(Cut here: the debugger wrote more, which no one was shown.)

## How to see the failure

Run from the repository root:

~~~~sh
#!/usr/bin/env bash
# Repro for t_3e1f069e. Run from the worktree root. Exits non-zero while the bug is there: a coder run that wrote
# BLOCKED.md and went idle gets its idle page (a wait card) through real flushes, and its stored state stays working.
# Two more tests: the coder's question (notification) must move to asking, and the answer (prompt) back to working.
# The worktree is not changed: engine/tests is copied to a work folder, this run's test is added, and only that test
# runs, against the worktree's own engine/muster code.
set -euo pipefail
root="$(pwd)"
here="$(cd "$(dirname "$0")" && pwd)"
[ -d "$root/engine/muster" ] || { echo "repro: run me from the worktree root" >&2; exit 2; }
py="${HERMES_PYTHON:-$root/engine/.venv/bin/python}"
work="${REPRO_WORK:-$(dirname "$here")/cache/repro}"
rm -rf "$work"
mkdir -p "$work"
cp -R "$root/engine/tests" "$work/tests"
cp "$here/test_blocked_role_idle.py" "$here/test_role_other_paths.py" "$work/tests/"
cat > "$work/pytest.ini" <<EOF
[pytest]
pythonpath = $root/engine .
addopts = --import-mode=importlib -p no:cacheprovider
EOF
cd "$work"
exec env -u MUSTER_PANE "$py" -m pytest -q tests/test_blocked_role_idle.py tests/test_role_other_paths.py
~~~~

## Deviations

- T1 commit 33f8bf4 — deviation: none — not fixed: none
- T2 commit 83c9a5c — deviation: none — not fixed: none
- T3 commit 6463286 — deviation: none — not fixed: none
- T4 commit 1123023 — deviation: none — not fixed: none
