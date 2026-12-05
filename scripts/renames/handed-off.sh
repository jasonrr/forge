#!/usr/bin/env bash
# One-time rewrite for the rename of "hand off" to "start a run" (docs/decisions/2026-12-04-glossary-renames.md, step 5).
# Usage: bash scripts/renames/handed-off.sh [repository ...]
# In each given repository's dev-loop file (.claude/dev-loop.md, .claude/tally-dev-loop.md) it changes the line
# "build-with: together" to "build-with: full-access" and "build-with: handed-off" to "build-with: sandboxed".
# In each data root of standalone muster (${MUSTER_HOME:-~/.muster}/data), of a Hermes-installed muster
# (${HERMES_HOME:-~/.hermes}/plugin-data/muster) and of each Hermes profile
# (${HERMES_HOME:-~/.hermes}/profiles/*/plugin-data/muster) it renames every intake/<card>/handed.json to
# intake/<card>/started.json, and renames the key "handed_off" of each entry of "candidates" in every
# intake/<card>/held.json to "sandboxed".
# A JSON file it cannot read or parse is reported on stderr and skipped. A repository that is not a directory stops the
# script (exit 2) before anything changes.
# Run it while no muster run works: it takes no lock. A dev-loop file is tracked: commit the change in that
# repository yourself. Safe to run twice.
set -euo pipefail
for repo in "$@"; do
  [ -d "$repo" ] || { echo "handed-off.sh: no such repository: $repo" >&2; exit 2; }
done
hh="${HERMES_HOME:-$HOME/.hermes}"
for root in "${MUSTER_HOME:-$HOME/.muster}/data" "$hh/plugin-data/muster" "$hh"/profiles/*/plugin-data/muster; do
  [ -d "$root/intake" ] || continue
  for f in "$root"/intake/*/handed.json; do
    [ -f "$f" ] || continue
    mv "$f" "${f%handed.json}started.json"
    echo "renamed $f"
  done
  for f in "$root"/intake/*/held.json; do
    [ -f "$f" ] || continue
    python3 - "$f" <<'PY'
import json, os, sys
p = sys.argv[1]
try:
    rec = json.load(open(p))
except (OSError, ValueError) as e:
    rec = None
    print("skipped %s: %s" % (p, e), file=sys.stderr)
changed = False
if isinstance(rec, dict) and isinstance(rec.get("candidates"), list):
    for cand in rec["candidates"]:
        if isinstance(cand, dict) and "handed_off" in cand:
            cand["sandboxed"] = cand.pop("handed_off")
            changed = True
if changed:
    with open(p + ".tmp", "w") as out:
        out.write(json.dumps(rec))
    os.replace(p + ".tmp", p)
    print("renamed the key in", p)
PY
  done
done
for repo in "$@"; do
  for f in "$repo/.claude/dev-loop.md" "$repo/.claude/tally-dev-loop.md"; do
    [ -f "$f" ] || continue
    if grep -q -E '^build-with: (together|handed-off)$' "$f"; then
      tmp=$(mktemp)
      sed -e 's/^build-with: together$/build-with: full-access/' -e 's/^build-with: handed-off$/build-with: sandboxed/' "$f" > "$tmp"
      cat "$tmp" > "$f"
      rm -f "$tmp"
      echo "renamed the line in $f"
    fi
  done
done
