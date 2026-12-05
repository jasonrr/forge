#!/usr/bin/env bash
# One-time rewrite for the rename of the setting "decide" to "mode" (docs/decisions/2026-12-04-glossary-renames.md, step 2).
# Usage: bash scripts/renames/decide-to-mode.sh [repository ...]
# It renames the "decide" key of every run.json of standalone muster (${MUSTER_HOME:-~/.muster}/data/runs/), of a
# Hermes-installed muster (${HERMES_HOME:-~/.hermes}/plugin-data/muster/runs/) and of each Hermes profile
# (${HERMES_HOME:-~/.hermes}/profiles/*/plugin-data/muster/runs/; a profile is its own Hermes home), and the line
# "decide: <value>" of each given repository's dev-loop file (.claude/dev-loop.md, .claude/tally-dev-loop.md).
# A run.json it cannot read or parse is reported on stderr and skipped; a failed write stops the script. A repository that is not a directory stops the
# script (exit 2) before anything changes.
# Run it while no muster run works: it takes no lock. A dev-loop file is tracked: commit the change in that
# repository yourself. Safe to run twice.
set -euo pipefail
for repo in "$@"; do
  [ -d "$repo" ] || { echo "decide-to-mode.sh: no such repository: $repo" >&2; exit 2; }
done
hh="${HERMES_HOME:-$HOME/.hermes}"
for runs in "${MUSTER_HOME:-$HOME/.muster}/data/runs" "$hh/plugin-data/muster/runs" "$hh"/profiles/*/plugin-data/muster/runs; do
  [ -d "$runs" ] || continue
  for f in "$runs"/*/run.json; do
    [ -f "$f" ] || continue
    python3 - "$f" <<'PY'
import json, os, sys
p = sys.argv[1]
try:
    run = json.load(open(p))
except (OSError, ValueError) as e:
    run = None
    print("skipped %s: %s" % (p, e), file=sys.stderr)
if isinstance(run, dict) and "decide" in run:
    run["mode"] = run.pop("decide")
    with open(p + ".tmp", "w") as out:
        out.write(json.dumps(run))
    os.replace(p + ".tmp", p)
    print("renamed the key in", p)
PY
  done
done
for repo in "$@"; do
  for f in "$repo/.claude/dev-loop.md" "$repo/.claude/tally-dev-loop.md"; do
    [ -f "$f" ] || continue
    if grep -q '^decide: ' "$f"; then
      tmp=$(mktemp)
      sed 's/^decide: /mode: /' "$f" > "$tmp"
      cat "$tmp" > "$f"
      rm -f "$tmp"
      echo "renamed the line in $f"
    fi
  done
done
