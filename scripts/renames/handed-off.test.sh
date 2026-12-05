#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
held='{"candidates": [{"card": "t_1", "issue": 5, "handed_off": true}], "issue": 9}'
p1="$tmp/hermes/profiles/p1/plugin-data/muster"
mkdir -p "$tmp/home/data/intake/t_1" "$tmp/home/data/intake/t_0" "$p1/intake/t_1" "$tmp/repo/.claude" "$tmp/repo2/.claude"
echo '{"card": "t_1"}' > "$tmp/home/data/intake/t_1/handed.json"
echo "$held" > "$tmp/home/data/intake/t_1/held.json"
echo '{"card": "t_1"}' > "$p1/intake/t_1/handed.json"
echo "$held" > "$p1/intake/t_1/held.json"
printf '{bad' > "$tmp/home/data/intake/t_0/held.json"
printf 'routing: on\nbuild-with: handed-off\n' > "$tmp/repo/.claude/dev-loop.md"
printf 'routing: on\nbuild-with: together\n' > "$tmp/real.md"
ln -s "$tmp/real.md" "$tmp/repo2/.claude/dev-loop.md"
printf 'old\n' > "$tmp/repo2/.claude/dev-loop.md.bak"
for _ in 1 2; do
  MUSTER_HOME="$tmp/home" HERMES_HOME="$tmp/hermes" bash scripts/renames/handed-off.sh "$tmp/repo" "$tmp/repo2" >/dev/null 2>&1
done
f="$tmp/repo/.claude/dev-loop.md"
grep -qx 'build-with: sandboxed' "$f"
grep -qx 'routing: on' "$f"
[ -L "$tmp/repo2/.claude/dev-loop.md" ]
grep -qx 'build-with: full-access' "$tmp/real.md"
[ "$(cat "$tmp/repo2/.claude/dev-loop.md.bak")" = old ]
for d in "$tmp/home/data" "$p1"; do
  [ -f "$d/intake/t_1/started.json" ]
  [ ! -e "$d/intake/t_1/handed.json" ]
  jq -e '.candidates[0].sandboxed == true and (.candidates[0] | has("handed_off") | not) and .issue == 9' "$d/intake/t_1/held.json" >/dev/null
done
[ "$(cat "$tmp/home/data/intake/t_0/held.json")" = '{bad' ]
echo '{"card": "t_9"}' > "$tmp/home/data/intake/t_1/handed.json"
rc=0; MUSTER_HOME="$tmp/home" HERMES_HOME="$tmp/hermes" bash scripts/renames/handed-off.sh "$tmp/nope" >/dev/null 2>&1 || rc=$?
[ "$rc" -eq 2 ]
[ -f "$tmp/home/data/intake/t_1/handed.json" ]
echo "handed-off.test.sh: OK"
