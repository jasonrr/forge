#!/usr/bin/env bash
# Confirm the installed skill can find its helper outside Forge.
set -euo pipefail
cd "$(dirname "$0")/.."
skill=skills/report/SKILL.md
grep -qx 'name: report' "$skill"
grep -Fq '../../scripts/report.py' "$skill"
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/plugin/skills" "$tmp/plugin/scripts"
cp -R skills/report "$tmp/plugin/skills/"
cp scripts/report.py "$tmp/plugin/scripts/"
git init -q "$tmp/my project"
cd "$tmp/my project"
touch "untracked file"
python3 "$tmp/plugin/skills/report/../../scripts/report.py" "$PWD" | python3 -c '
import json, sys
data = json.load(sys.stdin)
assert any(e["path"] == "untracked file" for e in data["checkouts"][0]["edits"]), data
'
