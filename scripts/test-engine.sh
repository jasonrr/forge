#!/usr/bin/env bash
# Run the engine's Python suite from inside engine/: two of its tests read paths relative to that folder.
# Usage: scripts/test-engine.sh [--skip-ok] [pytest arguments]
#   --skip-ok   exit 0 with a printed line when engine/.venv has no pytest (publish.sh passes it)
# The one interpreter is engine/.venv/bin/python (what `cd engine && uv sync` makes).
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
# MUSTER_PANE makes tests/test_standalone_e2e.py fail inside a muster pane.
exec env -u MUSTER_PANE "$py" -m pytest -q ${1+"$@"}
