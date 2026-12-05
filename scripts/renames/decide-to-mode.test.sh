#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/home/data/runs/t_1" "$tmp/home/data/runs/t_0" "$tmp/repo/.claude" "$tmp/repo2/.claude" "$tmp/hermes/profiles/p1/plugin-data/muster/runs/t_2"
echo '{"decide": "auto", "title": "x"}' > "$tmp/home/data/runs/t_1/run.json"
printf '{bad' > "$tmp/home/data/runs/t_0/run.json"
echo '{"decide": "yolo"}' > "$tmp/hermes/profiles/p1/plugin-data/muster/runs/t_2/run.json"
printf 'routing: on\ndecide: yolo\n' > "$tmp/repo/.claude/dev-loop.md"
printf 'old\n' > "$tmp/repo/.claude/dev-loop.md.bak"
printf 'routing: on\ndecide: yolo\n' > "$tmp/real.md"
ln -s "$tmp/real.md" "$tmp/repo2/.claude/dev-loop.md"
for _ in 1 2; do
  MUSTER_HOME="$tmp/home" HERMES_HOME="$tmp/hermes" bash scripts/renames/decide-to-mode.sh "$tmp/repo" "$tmp/repo2" >/dev/null 2>&1
done
jq -e '.mode == "auto" and (has("decide") | not) and .title == "x"' "$tmp/home/data/runs/t_1/run.json" >/dev/null
jq -e '.mode == "yolo" and (has("decide") | not)' "$tmp/hermes/profiles/p1/plugin-data/muster/runs/t_2/run.json" >/dev/null
[ "$(cat "$tmp/home/data/runs/t_0/run.json")" = '{bad' ]
f="$tmp/repo/.claude/dev-loop.md"
grep -qx 'mode: yolo' "$f"
if grep -q '^decide' "$f"; then echo "the decide line is still there" >&2; exit 1; fi
[ "$(cat "$f.bak")" = old ]
[ -L "$tmp/repo2/.claude/dev-loop.md" ]
grep -qx 'mode: yolo' "$tmp/real.md"
rc=0; MUSTER_HOME="$tmp/home" HERMES_HOME="$tmp/hermes" bash scripts/renames/decide-to-mode.sh "$tmp/nope" >/dev/null 2>&1 || rc=$?
[ "$rc" -eq 2 ]
echo "decide-to-mode.test.sh: OK"
