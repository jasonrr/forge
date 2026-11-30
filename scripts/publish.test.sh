#!/usr/bin/env bash
# Runs publish.sh's two engine version lines on copies of the engine's files, and checks the commit names them.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
t="$(mktemp -d "${TMPDIR:-/tmp}/forge.XXXXXX")"; trap 'rm -rf "$t"' EXIT
mkdir "$t/engine"; cp "$here/../engine/plugin.yaml" "$here/../engine/pyproject.toml" "$t/engine/"
lines=$(grep -E '^perl -pi .* engine/(plugin\.yaml|pyproject\.toml)$' "$here/publish.sh")
[ "$(printf '%s\n' "$lines" | wc -l | tr -d ' ')" = 2 ]
(cd "$t" && new=9.9.9 && eval "$lines")
grep -qx 'version: "9.9.9"' "$t/engine/plugin.yaml"
grep -qx 'version = "9.9.9"' "$t/engine/pyproject.toml"
[ "$(cat "$t/engine/plugin.yaml" "$t/engine/pyproject.toml" | grep -c '9\.9\.9')" = 2 ]  # no other line changed
grep -Eq '^git commit .* engine/plugin\.yaml engine/pyproject\.toml$' "$here/publish.sh"
echo "publish.test: ok"
