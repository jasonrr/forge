#!/usr/bin/env bash
# One-time rewrite for the rename of the setting "builder-model" to "build-model" (docs/decisions/2026-12-04-glossary-renames.md).
# Usage: bash scripts/renames/builder-model.sh <repository> ...
# It renames the line "builder-model: <value>" of each given repository's dev-loop file (.claude/dev-loop.md,
# .claude/tally-dev-loop.md). A repository that is not a directory stops the script (exit 2) before anything changes.
# A dev-loop file is tracked: commit the change in that repository yourself. Safe to run twice.
set -euo pipefail
for repo in "$@"; do
  [ -d "$repo" ] || { echo "builder-model.sh: no such repository: $repo" >&2; exit 2; }
done
for repo in "$@"; do
  for f in "$repo/.claude/dev-loop.md" "$repo/.claude/tally-dev-loop.md"; do
    [ -f "$f" ] || continue
    if grep -q '^builder-model: ' "$f"; then
      tmp=$(mktemp "${TMPDIR:-/tmp}/builder-model.XXXXXX")
      sed 's/^builder-model: /build-model: /' "$f" > "$tmp"
      cat "$tmp" > "$f"
      rm -f "$tmp"
      echo "renamed the line in $f"
    fi
  done
done
