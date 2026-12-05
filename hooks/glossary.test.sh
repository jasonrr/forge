#!/usr/bin/env bash
# Fails when a word that GLOSSARY.md retired is back: in a tracked or new file, or in a file's name.
# RETIRED holds one extended regular expression for each retired word, matched in any letter case. Each
# rename in docs/decisions/2026-12-04-glossary-renames.md adds its word here. The records of the past are
# skipped, and so are the _Avoid_ lines of GLOSSARY.md, which must name the retired words.
# Usage: bash hooks/glossary.test.sh [path ...]   (no path: the whole repository). Run from anywhere.
set -euo pipefail
cd "$(dirname "$0")/.."
RETIRED=('shel[fv]')
SKIP=(':!docs/decisions' ':!docs/learnings.md' ':!docs/plans' ':!engine/docs/plans' ':!GLOSSARY.md' ':!hooks/glossary.test.sh')
[ $# -gt 0 ] || set -- .
bad=0
for re in "${RETIRED[@]}"; do
  if git grep -n -I -i -E --untracked -e "$re" -- "$@" "${SKIP[@]}"; then bad=1; fi
  if git ls-files --cached --others --exclude-standard -- "$@" "${SKIP[@]}" | grep -i -E -- "$re"; then bad=1; fi
  if grep -n -i -E -- "$re" GLOSSARY.md | grep -v ':_Avoid_: '; then bad=1; fi
done
if [ "$bad" != 0 ]; then
  echo "glossary.test.sh: a retired word is back (the lines above). GLOSSARY.md names the word to use." >&2
  exit 1
fi
echo "glossary.test.sh: OK"
