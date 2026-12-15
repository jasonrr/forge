#!/usr/bin/env bash
# Installs everything forge and muster need on this Mac. It installs uv when missing, then runs install.py.
# Usage: bash scripts/install.sh [--check]
set -euo pipefail
[ "$(uname -s)" = Darwin ] || { echo "install.sh: this script is for macOS" >&2; exit 2; }
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PATH="$HOME/.local/bin:$PATH"
if ! command -v uv >/dev/null; then
  t="$(mktemp -d "${TMPDIR:-/tmp}/forge.XXXXXX")"; trap 'rm -rf "$t"' EXIT
  curl -fsSL -o "$t/uv.sh" https://astral.sh/uv/install.sh || { echo "install.sh: could not download uv's installer" >&2; exit 1; }
  sh "$t/uv.sh"
  command -v uv >/dev/null || { echo "install.sh: uv is still not on the PATH; open a new terminal and run this again" >&2; exit 1; }
fi
uv run --script "$here/install.py" "$@"
