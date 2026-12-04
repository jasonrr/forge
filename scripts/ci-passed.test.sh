#!/usr/bin/env bash
# Checks ci-passed.sh with a stand-in gh (one scripted answer per call) and a sleep that does nothing.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
t="$(mktemp -d "${TMPDIR:-/tmp}/forge.XXXXXX")"; trap 'rm -rf "$t"' EXIT
mkdir -p "$t/bin"
# gh prints line 1 of $t/runs and deletes it unless it is the last; the line "fail" makes it exit 1.
cat > "$t/bin/gh" <<'EOF'
#!/bin/sh
line=$(sed -n 1p "$RUNS")
[ "$(wc -l < "$RUNS")" -gt 1 ] && sed -i.bak 1d "$RUNS"
[ "$line" = fail ] && exit 1
echo "$line"
exit 0
EOF
printf '#!/bin/sh\nexit 0\n' > "$t/bin/sleep"; chmod +x "$t/bin/gh" "$t/bin/sleep"
run() { printf "$1" > "$t/runs"; PATH="$t/bin:$PATH" RUNS="$t/runs" bash "$here/ci-passed.sh" 0123456789abcdef 2>&1; }
run 'completed success\n'
if out=$(run 'completed failure\n'); then echo "expected exit 1" >&2; exit 1; fi
echo "$out" | grep -q failure
run 'null null\nin_progress \ncompleted success\n'
if run 'null null\n' >/dev/null; then echo "expected exit 1 on no finished run" >&2; exit 1; fi
run 'fail\ncompleted success\n'
echo "ci-passed.test: ok"
