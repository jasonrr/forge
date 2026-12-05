#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/home/data/runs/t_1" "$tmp/repo/.claude"
echo '{"decide": "auto", "title": "x"}' > "$tmp/home/data/runs/t_1/run.json"
printf 'routing: on\ndecide: yolo\n' > "$tmp/repo/.claude/dev-loop.md"
for _ in 1 2; do
  MUSTER_HOME="$tmp/home" HERMES_HOME="$tmp/hermes" bash scripts/renames/decide-to-mode.sh "$tmp/repo" >/dev/null
done
jq -e '.mode == "auto" and (has("decide") | not) and .title == "x"' "$tmp/home/data/runs/t_1/run.json" >/dev/null
f="$tmp/repo/.claude/dev-loop.md"
grep -qx 'mode: yolo' "$f"
if grep -q '^decide' "$f"; then echo "the decide line is still there" >&2; exit 1; fi
echo "decide-to-mode.test.sh: OK"
