#!/usr/bin/env bash
# Run the engine's Python suite from inside engine/: two of its tests read paths relative to that folder.
# Usage: scripts/test-engine.sh [--skip-ok] [pytest arguments]
#   --skip-ok   exit 0 with a printed line when no Python with pytest is found (publish.sh passes it)
# The interpreter is the first of these that can import pytest: HERMES_PYTHON, Hermes's .venv, Hermes's venv,
# then engine/.venv (what `cd engine && uv sync` makes: the only one a shut-in muster role has, with no Hermes).
set -euo pipefail
cd "$(dirname "$0")/../engine"
skip_ok=""
if [ "${1:-}" = --skip-ok ]; then skip_ok=1; shift; fi
py=""
for c in "${HERMES_PYTHON:-}" "$HOME/.hermes/hermes-agent/.venv/bin/python" "$HOME/.hermes/hermes-agent/venv/bin/python" "$PWD/.venv/bin/python"; do
  if [ -n "$c" ] && [ -x "$c" ] && "$c" -c 'import pytest' 2>/dev/null; then py="$c"; break; fi
done
if [ -z "$py" ]; then
  why="no Python with pytest (tried HERMES_PYTHON, .venv and venv under $HOME/.hermes/hermes-agent, then engine/.venv)"
  if [ -n "$skip_ok" ]; then echo "test-engine: $why; skipping the engine suite"; exit 0; fi
  echo "test-engine: $why; set HERMES_PYTHON" >&2; exit 1
fi
# MUSTER_PANE makes tests/test_standalone_e2e.py fail inside a muster pane.
exec env -u MUSTER_PANE "$py" -m pytest -q ${1+"$@"}
