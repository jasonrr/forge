#!/usr/bin/env bash
# Every file a skill folder shares with engine/ (a link, or a copy when a harness does not follow links)
# is byte-equal to its one source under engine/. Run from anywhere.
set -euo pipefail
cd "$(dirname "$0")/.."
pairs=()   # "<the shared path>=<its source under engine/>", added by later tasks
for pair in "${pairs[@]+"${pairs[@]}"}"; do
  dst=${pair%%=*}; src=${pair#*=}
  [ -f "$src" ] || { echo "standards.test.sh: missing source $src" >&2; exit 1; }
  [ -f "$dst" ] || { echo "standards.test.sh: missing or dangling $dst" >&2; exit 1; }
  cmp -s "$dst" "$src" || { echo "standards.test.sh: $dst differs from $src: run cp $src $dst" >&2; exit 1; }
done
echo "standards.test.sh: OK"
