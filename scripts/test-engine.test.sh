#!/usr/bin/env bash
# Checks test-engine.sh with a stand-in interpreter: the skip rule, the order it looks in, the folder it runs in, what it passes.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
t="$(mktemp -d "${TMPDIR:-/tmp}/forge.XXXXXX")"; trap 'rm -rf "$t"' EXIT
# No interpreter (an empty HOME hides Hermes's two; a copy of the layout has no engine/.venv, which a real checkout
# may): exit 1 by default, exit 0 with a printed line under --skip-ok.
mkdir -p "$t/home" "$t/bare/scripts" "$t/bare/engine"; cp "$here/test-engine.sh" "$t/bare/scripts/"
if out=$(HOME="$t/home" HERMES_PYTHON="$t/none" bash "$t/bare/scripts/test-engine.sh" 2>&1); then echo "expected exit 1: $out" >&2; exit 1; fi
echo "$out" | grep -q "no Python with pytest"
out=$(HOME="$t/home" HERMES_PYTHON="$t/none" bash "$t/bare/scripts/test-engine.sh" --skip-ok 2>&1)
echo "$out" | grep -q "skipping the engine suite"
# A stand-in interpreter records the folder, MUSTER_PANE and its arguments.
cat > "$t/py" <<'EOF'
#!/bin/sh
[ "$1" = -c ] && exit 0
{ pwd -P; echo "pane=${MUSTER_PANE-unset}"; printf '%s\n' "$@"; } > "$REC"
EOF
chmod +x "$t/py"
REC="$t/rec" MUSTER_PANE=1 HERMES_PYTHON="$t/py" bash "$here/test-engine.sh" tests/test_cli.py
[ "$(sed -n 1p "$t/rec")" = "$(cd "$here/../engine" && pwd -P)" ]
grep -qx "pane=unset" "$t/rec"
[ "$(sed -n '3,$p' "$t/rec" | tr '\n' ' ')" = "-m pytest -q tests/test_cli.py " ]
# Order: HERMES_PYTHON without pytest is passed over, .venv comes before venv, venv is used when it is the only one.
printf '#!/bin/sh\nexit 1\n' > "$t/bad"; chmod +x "$t/bad"
h="$t/home/.hermes/hermes-agent"; mkdir -p "$h/venv/bin" "$h/.venv/bin"
printf '#!/bin/sh\n[ "$1" = -c ] && exit 0\necho venv > "$REC"\n' > "$h/venv/bin/python"; chmod +x "$h/venv/bin/python"
REC="$t/rec2" HOME="$t/home" HERMES_PYTHON="$t/bad" bash "$here/test-engine.sh"; [ "$(cat "$t/rec2")" = venv ]
printf '#!/bin/sh\n[ "$1" = -c ] && exit 0\necho dotvenv > "$REC"\n' > "$h/.venv/bin/python"; chmod +x "$h/.venv/bin/python"
REC="$t/rec2" HOME="$t/home" HERMES_PYTHON="$t/bad" bash "$here/test-engine.sh"; [ "$(cat "$t/rec2")" = dotvenv ]
# Last resort: the engine's own .venv, in a copy of the layout so the real engine/ is not touched.
mkdir -p "$t/copy/scripts" "$t/copy/engine/.venv/bin" "$t/empty"; cp "$here/test-engine.sh" "$t/copy/scripts/"
printf '#!/bin/sh\n[ "$1" = -c ] && exit 0\necho own > "$REC"\n' > "$t/copy/engine/.venv/bin/python"; chmod +x "$t/copy/engine/.venv/bin/python"
REC="$t/rec3" HOME="$t/empty" HERMES_PYTHON="$t/bad" bash "$t/copy/scripts/test-engine.sh"; [ "$(cat "$t/rec3")" = own ]
echo "test-engine.test: ok"
