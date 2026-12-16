#!/usr/bin/env bash
# Checks test-engine.sh with a stand-in interpreter: the skip rule, the folder it runs in, what it passes.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
t="$(mktemp -d "${TMPDIR:-/tmp}/forge.XXXXXX")"; trap 'rm -rf "$t"' EXIT
# A copy of the layout, so a real engine/.venv is not seen: no interpreter exits 1 by default, 0 with a printed line under --skip-ok.
mkdir -p "$t/bare/scripts" "$t/bare/engine"; cp "$here/test-engine.sh" "$t/bare/scripts/"
if out=$(bash "$t/bare/scripts/test-engine.sh" 2>&1); then echo "expected exit 1: $out" >&2; exit 1; fi
echo "$out" | grep -q "no Python with pytest at engine/.venv"
echo "$out" | grep -q "run: cd engine && uv sync"
out=$(bash "$t/bare/scripts/test-engine.sh" --skip-ok 2>&1)
echo "$out" | grep -q "skipping the engine suite"
# A stand-in engine/.venv python records the folder, MUSTER_PANE, MUSTER_RELAY and its arguments.
mkdir -p "$t/copy/scripts" "$t/copy/engine/.venv/bin"; cp "$here/test-engine.sh" "$t/copy/scripts/"
cat > "$t/copy/engine/.venv/bin/python" <<'EOF'
#!/bin/sh
[ "$1" = -c ] && exit 0
{ pwd -P; echo "pane=${MUSTER_PANE-unset} relay=${MUSTER_RELAY-unset}"; printf '%s\n' "$@"; } > "$REC"
EOF
chmod +x "$t/copy/engine/.venv/bin/python"
REC="$t/rec" MUSTER_PANE=1 MUSTER_RELAY=r1 bash "$t/copy/scripts/test-engine.sh" tests/test_cli.py
[ "$(sed -n 1p "$t/rec")" = "$(cd "$t/copy/engine" && pwd -P)" ]
grep -qx "pane=unset relay=unset" "$t/rec"
[ "$(sed -n '3,$p' "$t/rec" | tr '\n' ' ')" = "-m pytest -q tests/test_cli.py " ]
REC="$t/rec" bash "$t/copy/scripts/test-engine.sh" -k cleanup
[ "$(sed -n '3,$p' "$t/rec" | tr '\n' ' ')" = "-m pytest -q -n auto --dist loadgroup -k cleanup " ]
echo "test-engine.test: ok"
