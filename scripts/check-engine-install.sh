#!/usr/bin/env bash
# Prove the one editable install of the engine from this repository, in scratch folders. It leaves ~/.muster
# and every file under engine/ as they were, and checks that it did.
# Usage: scripts/check-engine-install.sh
set -euo pipefail
cd "$(dirname "$0")/.."
die() { echo "check-engine-install: $*" >&2; exit 1; }
[ $# = 0 ] || die "it takes no arguments"
for tool in uv; do command -v "$tool" >/dev/null || die "$tool not found"; done
t="$(mktemp -d)"; trap 'rm -rf "$t"' EXIT
export MUSTER_HOME="$t/muster"   # nothing below may read ~/.muster

# An editable install, so muster reads engine/prompts through this checkout.
UV_TOOL_DIR="$t/tools" UV_TOOL_BIN_DIR="$t/bin" uv tool install -q --editable engine
"$t/bin/muster" launch --help >/dev/null
py=$(echo "$t"/tools/*/bin/python)
[ "$("$py" -c 'from muster import config; print(config.PROMPTS)')" = "$(pwd -P)/engine/prompts" ] \
  || die "standalone muster does not read prompts from engine/prompts"

[ -z "$(git status --porcelain -- engine)" ] || die "the proof left files under engine/: $(git status --porcelain -- engine)"
echo "check-engine-install: ok"
