# Root cause: A working run that is quiet too long tells the human

Status: the run's orchestrator read this root cause and chose to fix it. A debugger that was shut in wrote it and the script below. The fix removes the cause, makes the script stop showing the failure, and adds a test that fails without the fix.

## Root cause

What `repro.sh` does not show: it does not run a real agent with a real hung `cat`. It builds the same records in a temp home: a working pipeline run at step review, last tool 27 min ago. It stubs the multiplexer answer ("working"). Then it runs the real `states.sweep` (what `muster flush` calls) and the real `status.snapshot`. I could not read the incident's own run folder (`~/.muster/data/runs/t_4a4d644f` is behind the wall). So I do not know if that agent was Claude Code or pi/omp. The script covers both.

# Root cause

Decision first: muster has no check that reads the time of the last tool event. The only "nothing moves" check for a working run is `stuck`. A hung command beats `stuck` in two ways, and even a `stuck` result never reaches the top-level `problems` list.

`stuck` for state `working` means two things together. The run's records have not changed for 900 s (`engine/muster/states.py:45`, the `working` row; `limit()` at `states.py:277` keeps 900 for both a pipeline step and a role run). And the multiplexer does not say an agent works. A hung shell command defeats this:

1. **The multiplexer says "working", so `stuck` is dropped.** `states.check()`, `engine/muster/states.py:423-425`: for a `stuck` problem with actor `session`, it calls `live()` (`states.py:383-395`). `live()` returns True when any pane's `agent_status` is `working`. A shell that waits on stdin keeps the pane at `working` for ever. So `problem = None`. This is by design ("an agent works ... unknown

(Cut here: the debugger wrote more, which no one was shown.)

## How to see the failure

Run from the repository root:

~~~~sh
#!/usr/bin/env bash
# Run from the worktree root. Exits non-zero while a working run whose last command hangs gets no row in
# `muster status`'s top-level problems list. Writes nothing in the worktree.
set -uo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
cache="${here%/scratch}/cache"
mkdir -p "$cache/pytest"
cd engine || exit 2
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD"
env -u MUSTER_PANE .venv/bin/python -m pytest -q -p no:cacheprovider --basetemp="$cache/pytest" \
  --rootdir="$here" --confcutdir="$here" -c /dev/null -p tests.conftest "$here/test_quiet_repro.py" "$@"
~~~~

## Deviations

- T1 commit 71d6fde — deviation: none — not fixed: none
- T2 commit dbdd785 — deviation: none — not fixed: p3 notes in the pull request comment "Task 2: notes from the review, not fixed"
