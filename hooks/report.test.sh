#!/usr/bin/env bash
# Confirm the installed skill can find its helper outside Forge.
set -euo pipefail
cd "$(dirname "$0")/.."
skill=skills/report/SKILL.md
grep -qx 'name: report' "$skill"
grep -Fq '../../scripts/report.py' "$skill"
grep -Fq 'standard.md' "$skill"
grep -Fq -- '--recent' "$skill"
grep -Fq 'muster report' "$skill"
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/plugin/skills" "$tmp/plugin/scripts"
cp -R skills/report "$tmp/plugin/skills/"
cp scripts/report.py "$tmp/plugin/scripts/"
git init -q "$tmp/my project"
cd "$tmp/my project"
standard="$tmp/plugin/skills/report/standard.md"
for rule in "say so and stop" "Release now" "drop that recommendation" "feedback" "unverified outcomes" "unknown" "on request"; do
  grep -Fq "$rule" "$standard"
done
touch "untracked file"
python3 "$tmp/plugin/skills/report/../../scripts/report.py" "$PWD" --recent | python3 -c '
import json, sys
data = json.load(sys.stdin)
assert data["recent"] == [] and data["limitations"], data
assert any(e["path"] == "untracked file" for e in data["checkouts"][0]["edits"]), data
'
