#!/usr/bin/env bash
# Every file a skill folder shares with engine/ (a link, or a copy when a harness does not follow links)
# is byte-equal to its one source under engine/. Run from anywhere.
set -euo pipefail
cd "$(dirname "$0")/.."
# "<the shared path>=<its source under engine/>"
pairs=(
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
)
for pair in "${pairs[@]+"${pairs[@]}"}"; do
  dst=${pair%%=*}; src=${pair#*=}
  [ -f "$src" ] || { echo "standards.test.sh: missing source $src" >&2; exit 1; }
  [ -f "$dst" ] || { echo "standards.test.sh: missing or dangling $dst" >&2; exit 1; }
  cmp -s "$dst" "$src" || { echo "standards.test.sh: $dst differs from $src: run cp $src $dst" >&2; exit 1; }
done
echo "standards.test.sh: OK"
