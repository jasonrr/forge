#!/usr/bin/env bash
# Every shared file is a regular copy of its source under engine/, and the root AGENTS.md stays a short map
# (at most 12000 bytes). Run from anywhere.
set -euo pipefail
cd "$(dirname "$0")/.."
# "<the shared path>=<its source under engine/>"
pairs=(
  skills/report/standard.md=engine/muster/report.md
  scripts/report.py=engine/muster/report.py
  skills/brainstorm/standard.md=engine/prompts/standards/design.md
  skills/review-branch/standard.md=engine/prompts/standards/review.md
  skills/build/standard.md=engine/prompts/standards/implement.md
  skills/build/review-standard.md=engine/prompts/standards/review.md
  skills/plan/standard.md=engine/prompts/standards/plan-format.md
  skills/plan/review-standard.md=engine/prompts/standards/review.md
  skills/debug/standard.md=engine/prompts/standards/debug.md
  skills/coordinate/SKILL.md=engine/skills/coordinate/SKILL.md
  skills/coordinate/standard.md=engine/prompts/standards/review.md
  skills/coordinate/design.md=engine/prompts/standards/design.md
  engine/skills/coordinate/standard.md=engine/prompts/standards/review.md
  engine/skills/coordinate/design.md=engine/prompts/standards/design.md
  hooks/inbox.js=engine/muster/claude_inbox/hooks/inbox.js
)
for pair in "${pairs[@]+"${pairs[@]}"}"; do
  dst=${pair%%=*}; src=${pair#*=}
  [ -f "$src" ] || { echo "standards.test.sh: missing source $src" >&2; exit 1; }
  [ -f "$dst" ] && [ ! -L "$dst" ] || { echo "standards.test.sh: $dst must be a regular copy" >&2; exit 1; }
  cmp -s "$dst" "$src" || { echo "standards.test.sh: $dst differs from $src: run cp $src $dst" >&2; exit 1; }
done
size=$(($(wc -c < AGENTS.md)))
if [ "$size" -gt 12000 ]; then
  echo "standards.test.sh: AGENTS.md is $size bytes, the limit is 12000: move text to the AGENTS.md of the folder it is about (hooks/, multiplexers/, skills/, scripts/, engine/ or home/)" >&2
  exit 1
fi
# Coordinator messages must never bypass the run-addressed guard.
if grep -q 'orca terminal send' engine/skills/coordinate/SKILL.md; then
  echo "standards.test.sh: coordinator bypasses Orca delivery guard" >&2
  exit 1
fi
grep -q 'muster message <run>' engine/skills/coordinate/SKILL.md
echo "standards.test.sh: OK"
