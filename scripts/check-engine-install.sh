#!/usr/bin/env bash
# Prove both installs of the engine from this repository, in scratch homes. It leaves ~/.muster, the real
# Hermes home's plugins and settings, and every file under engine/ as they were, and checks that it did.
# Usage: scripts/check-engine-install.sh [<40-character commit SHA that is pushed to origin>]
#   With a SHA, Hermes installs that commit (a branch before its merge). With none, it installs main.
set -euo pipefail
cd "$(dirname "$0")/.."
die() { echo "check-engine-install: $*" >&2; exit 1; }
for tool in uv hermes jq; do command -v "$tool" >/dev/null || die "$tool not found"; done
t="$(mktemp -d)"; trap 'rm -rf "$t"' EXIT
export MUSTER_HOME="$t/muster"   # nothing below may read ~/.muster
real="${HERMES_HOME:-$HOME/.hermes}"
snap() { { ls -A "$real/plugins" || true; cat "$real/plugins/.install-metadata.json" "$real/config.yaml" || true; } 2>/dev/null | cksum; }
before=$(snap)

# 1. Standalone: an editable install, so muster reads engine/prompts through this checkout.
UV_TOOL_DIR="$t/tools" UV_TOOL_BIN_DIR="$t/bin" uv tool install -q --editable engine
"$t/bin/muster" launch --help >/dev/null
py=$(echo "$t"/tools/*/bin/python)
[ "$("$py" -c 'from muster import config; print(config.PROMPTS)')" = "$(pwd -P)/engine/prompts" ] \
  || die "standalone muster does not read prompts from engine/prompts"

# 2. Hermes: the subfolder installs as the plugin "muster", and only engine/ is copied.
export HERMES_HOME="$t/hermes"; mkdir -p "$HERMES_HOME"
hermes plugins install "jasonrr/forge#engine" ${1:+--ref "$1"} --no-enable </dev/null
p="$HERMES_HOME/plugins/muster"
[ -d "$p" ] || die "the plugin folder is not named muster: $(ls "$HERMES_HOME/plugins")"
# engine/ has a skills/ folder of its own (coordinate), so the root's folders are told apart by ones only the root has.
[ ! -e "$p/hooks" ] && [ ! -e "$p/herdr" ] && [ ! -e "$p/engine" ] || die "more than engine/ was installed"
[ -f "$p/skills/coordinate/SKILL.md" ] || die "$p/skills/coordinate/SKILL.md missing"
if [ -n "${1:-}" ]; then  # the installed tree is that commit's engine/, file for file
  git ls-tree -r --name-only "$1" -- engine | sed 's#^engine/##' | while read -r f; do
    if [ -L "$p/$f" ]; then  # a link inside engine/: same target, and it resolves
      [ "$(readlink "$p/$f")" = "$(git show "$1:engine/$f")" ] && [ -f "$p/$f" ] || die "$p/$f is not the link $1:engine/$f"
    else
      git show "$1:engine/$f" | cmp -s - "$p/$f" || die "$p/$f differs from $1:engine/$f"
    fi
  done
fi
for f in plugin.yaml __init__.py muster/cli.py prompts/role-coder.md scripts/muster-flush.sh; do
  [ -f "$p/$f" ] || die "$p/$f missing"
done
src=$(jq -r .muster.source "$HERMES_HOME/plugins/.install-metadata.json")
[ "$src" = "https://github.com/jasonrr/forge.git#engine" ] || die "unexpected source in .install-metadata.json: $src"
[ "$(snap)" = "$before" ] || die "the real Hermes home $real changed during the proof"
[ -z "$(git status --porcelain -- engine)" ] || die "the proof left files under engine/: $(git status --porcelain -- engine)"
echo "check-engine-install: ok (standalone and Hermes)"
