#!/usr/bin/env bash
# Run the engine's Python suite from inside engine/: two of its tests read paths relative to that folder.
# Usage: scripts/test-engine.sh [--skip-ok] [pytest arguments]
#   --skip-ok   exit 0 with a printed line when engine/.venv has no pytest# The one interpreter is engine/.venv/bin/python (what `cd engine && uv sync` makes).
set -euo pipefail
cd "$(dirname "$0")/../engine"
skip_ok=""
if [ "${1:-}" = --skip-ok ]; then skip_ok=1; shift; fi
py="$PWD/.venv/bin/python"
if ! { [ -x "$py" ] && "$py" -c 'import pytest' 2>/dev/null; }; then
  why="no Python with pytest at engine/.venv"
  if [ -n "$skip_ok" ]; then echo "test-engine: $why; skipping the engine suite"; exit 0; fi
  echo "test-engine: $why; run: cd engine && uv sync" >&2; exit 1
fi
# MUSTER_PANE and MUSTER_RELAY make muster decisions answer refuse an agent, and tests answer as the person.
# A run that names no test file goes in parallel on 6 workers (about 2 min, not 9): more saved no time, and several agents
# test at once on one Mac, each worker about 130 MB. CI uses -n auto on its own machine. loadgroup keeps each walk module on one
# worker so its SEEN check runs. A named file (a live test) or -s/--pdb/--trace (a debug run) stays in one process. -n 0 forces one process.
par=(); "$py" -c 'import xdist' 2>/dev/null && par=(-n 6 --dist loadgroup)
for a in "$@"; do case "$a" in tests*|*.py|*::*|-s|--pdb|--trace) par=() ;; esac; done
exec env -u MUSTER_PANE -u MUSTER_RELAY -u FORGE_NEVER_ASK "$py" -m pytest -q ${par[@]+"${par[@]}"} ${1+"$@"}
