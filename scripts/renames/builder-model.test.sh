#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/repo/.claude" "$tmp/repo2/.claude"
printf 'mode: yolo\nbuilder-model: sonnet\n' > "$tmp/repo/.claude/dev-loop.md"
printf 'mode: yolo\nbuilder-model: sonnet\n' > "$tmp/repo/.claude/tally-dev-loop.md"
cp "$tmp/repo/.claude/dev-loop.md" "$tmp/before.md"
rc=0; bash scripts/renames/builder-model.sh "$tmp/repo" "$tmp/nope" >/dev/null 2>&1 || rc=$?
[ "$rc" -eq 2 ]
cmp "$tmp/before.md" "$tmp/repo/.claude/dev-loop.md"
cmp "$tmp/before.md" "$tmp/repo/.claude/tally-dev-loop.md"
rm "$tmp/before.md"
printf 'mode: yolo\nbuilder-model: sonnet\n' > "$tmp/real.md"
ln -s "$tmp/real.md" "$tmp/repo2/.claude/dev-loop.md"
printf 'old' > "$tmp/repo2/.claude/dev-loop.md.bak"
for _ in 1 2; do
  bash scripts/renames/builder-model.sh "$tmp/repo" "$tmp/repo2" >/dev/null 2>&1
done
f="$tmp/repo/.claude/dev-loop.md"
grep -qx 'build-model: sonnet' "$f"
grep -qx 'mode: yolo' "$f"
grep -qx 'build-model: sonnet' "$tmp/repo/.claude/tally-dev-loop.md"
grep -qx 'mode: yolo' "$tmp/repo/.claude/tally-dev-loop.md"
[ -L "$tmp/repo2/.claude/dev-loop.md" ]
grep -qx 'build-model: sonnet' "$tmp/real.md"
grep -qx 'mode: yolo' "$tmp/real.md"
[ "$(cat "$tmp/repo2/.claude/dev-loop.md.bak")" = old ]
if grep -r -q builder-model "$tmp"; then echo "builder-model is still there" >&2; exit 1; fi
rc=0; bash scripts/renames/builder-model.sh "$tmp/nope" >/dev/null 2>&1 || rc=$?
[ "$rc" -eq 2 ]
echo "builder-model.test.sh: OK"
