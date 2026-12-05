#!/usr/bin/env bash
# One-time rewrite for the retired word "park" (docs/decisions/2026-12-04-glossary-renames.md, step 3).
# Usage: bash scripts/renames/parked.sh
# It renames the show tool's saved page records (*.parked -> *.hidden, *.parked.hold -> *.hidden.hold) under
# ${FORGE_SHOW_DIR:-~/.cache/forge/show}/remote/, and the task keys "parked" -> "issue" and "parked_filed" ->
# "issue_findings" of every pipeline.json of standalone muster (${MUSTER_HOME:-~/.muster}/data/runs/) and of a
# Hermes-installed muster (${HERMES_HOME:-~/.hermes}/plugin-data/muster/runs/).
# Run it while no muster run works and no show watcher runs: it takes no lock. Safe to run twice.
set -euo pipefail
show="${FORGE_SHOW_DIR:-$HOME/.cache/forge/show}/remote"
if [ -d "$show" ]; then
  find "$show" -type f \( -name '*.parked' -o -name '*.parked.hold' \) | while IFS= read -r f; do
    case "$f" in *.parked.hold) to="${f%.parked.hold}.hidden.hold" ;; *) to="${f%.parked}.hidden" ;; esac
    mv "$f" "$to"; echo "renamed $f"
  done
fi
for runs in "${MUSTER_HOME:-$HOME/.muster}/data/runs" "${HERMES_HOME:-$HOME/.hermes}/plugin-data/muster/runs"; do
  [ -d "$runs" ] || continue
  for f in "$runs"/*/pipeline.json; do
    [ -f "$f" ] || continue
    python3 - "$f" <<'PY'
import json, os, sys
p = sys.argv[1]
state = json.load(open(p))
changed = False
for t in state.get("tasks") or []:
    for old, new in (("parked", "issue"), ("parked_filed", "issue_findings")):
        if old in t:
            t[new] = t.pop(old)
            changed = True
if changed:
    with open(p + ".tmp", "w") as out:
        out.write(json.dumps(state))
    os.replace(p + ".tmp", p)
    print("renamed the keys in", p)
PY
  done
done
