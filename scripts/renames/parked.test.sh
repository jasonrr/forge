#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/show/remote/box" "$tmp/home/data/runs/t_1"
echo '{}' > "$tmp/show/remote/box/t5-chk.parked"
echo '{}' > "$tmp/show/remote/box/t6.parked.hold"
echo '{"tasks": [{"n": 1, "parked": "https://x/1", "parked_filed": [["a"]]}, {"n": 2}], "note": "x"}' > "$tmp/home/data/runs/t_1/pipeline.json"
for _ in 1 2; do
  FORGE_SHOW_DIR="$tmp/show" MUSTER_HOME="$tmp/home" HERMES_HOME="$tmp/hermes" bash scripts/renames/parked.sh >/dev/null 2>&1
done
[ -f "$tmp/show/remote/box/t5-chk.hidden" ]
[ -f "$tmp/show/remote/box/t6.hidden.hold" ]
if find "$tmp" -name '*parked*' | grep -q .; then echo "a parked file is left" >&2; exit 1; fi
jq -e '.tasks[0].issue == "https://x/1" and .tasks[0].issue_findings == [["a"]] and (.tasks[0] | has("parked") | not) and .note == "x"' "$tmp/home/data/runs/t_1/pipeline.json" >/dev/null
echo "parked.test.sh: OK"
