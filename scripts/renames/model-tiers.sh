#!/usr/bin/env bash
# One-time rewrite for the rename of the engine setting model_tiers to model_names
# (docs/decisions/2026-12-04-glossary-renames.md, step 4).
# Usage: bash scripts/renames/model-tiers.sh
# It renames the key in standalone muster's settings (${MUSTER_HOME:-~/.muster}/config.toml) and in Hermes's
# config.yaml (${HERMES_HOME:-~/.hermes}/config.yaml). Safe to run twice.
set -euo pipefail
hh="${HERMES_HOME:-$HOME/.hermes}"
for f in "${MUSTER_HOME:-$HOME/.muster}/config.toml" "$hh/config.yaml" "$hh"/profiles/*/config.yaml; do
  [ -f "$f" ] || continue
  if grep -q -E '^[[:space:]]*model_tiers[[:space:]]*[=:]' "$f"; then
    tmp=$(mktemp "${TMPDIR:-/tmp}/model-tiers.XXXXXX"); sed -E 's/^([[:space:]]*)model_tiers([[:space:]]*[=:])/\1model_names\2/' "$f" > "$tmp"; cat "$tmp" > "$f"; rm -f "$tmp"
    echo "renamed the key in $f"
  fi
done
