#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/home" "$tmp/hermes/profiles/p1"
printf 'agent_kind = "claude"\nmodel_tiers = ["codex:sonnet=gpt-x"]\n' > "$tmp/home/config.toml"
printf '      model_tiers:\n        - codex:sonnet=gpt-x\n' > "$tmp/hermes/config.yaml"
printf '      model_tiers:\n        - codex:sonnet=gpt-x\n' > "$tmp/hermes/profiles/p1/config.yaml"
for _ in 1 2; do
  MUSTER_HOME="$tmp/home" HERMES_HOME="$tmp/hermes" bash scripts/renames/model-tiers.sh >/dev/null 2>&1
done
grep -qx 'model_names = \["codex:sonnet=gpt-x"\]' "$tmp/home/config.toml"
grep -qx 'agent_kind = "claude"' "$tmp/home/config.toml"
for f in "$tmp/hermes/config.yaml" "$tmp/hermes/profiles/p1/config.yaml"; do
  grep -q '^      model_names:$' "$f"
  grep -qx '        - codex:sonnet=gpt-x' "$f"
done
if grep -r -q model_tiers "$tmp"; then echo "the old key is still there" >&2; exit 1; fi
echo "model-tiers.test.sh: OK"
