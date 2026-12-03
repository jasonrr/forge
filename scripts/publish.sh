#!/usr/bin/env bash
# Ship forge: test (the engine's Python suite too, when a Python with pytest is found), bump the version in the
# Claude, Codex and pi manifests and the engine's two version fields, commit, tag, push to main, then refresh the local Claude Code, Codex and omp installs.
# Usage: scripts/publish.sh [patch|minor|major|X.Y.Z]   (default: patch)
set -euo pipefail
cd "$(dirname "$0")/.."
die() { echo "publish: $*" >&2; exit 1; }

[ "$(git branch --show-current)" = main ] || die "not on main"
[ -z "$(git status --porcelain)" ] || die "working tree not clean"
git fetch -q origin main --tags
[ "$(git rev-parse HEAD)" = "$(git rev-parse origin/main)" ] || die "main is not at origin/main; pull or push first"

cur=$(jq -r .version .claude-plugin/plugin.json)
[ "$cur" = "$(jq -r .version .codex-plugin/plugin.json)" ] || die "plugin.json ($cur) and .codex-plugin/plugin.json versions differ"
[ "$cur" = "$(jq -r .version package.json)" ] || die "plugin.json ($cur) and package.json versions differ"
IFS=. read -r ma mi pa <<<"$cur"
case "${1:-patch}" in
  patch) new="$ma.$mi.$((pa + 1))" ;;
  minor) new="$ma.$((mi + 1)).0" ;;
  major) new="$((ma + 1)).0.0" ;;
  *)     [[ "$1" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || die "usage: $0 [patch|minor|major|X.Y.Z]"; new="$1" ;;
esac
! git rev-parse -q --verify "refs/tags/v$new" >/dev/null || die "tag v$new already exists"

bash hooks/session-start.test.sh
bash hooks/standards.test.sh
bash hooks/multiplexers.test.sh
node --test show/*.test.mjs
node --test herdr/mods/forge/model.test.js herdr/mods/forge/contract.test.js
node --experimental-strip-types --no-warnings --test pi/extensions/*.test.mjs
node --experimental-strip-types --no-warnings --input-type=module -e 'await import(new URL("pi/extensions/routing.ts", "file://" + process.cwd() + "/"))'
if command -v herdr-app >/dev/null; then herdr-app check herdr/mods/forge; herdr-app check herdr/mods/forge-show; else echo "publish: no herdr-app here; skipping the mod check"; fi
bash scripts/test-engine.test.sh
bash scripts/publish.test.sh
KANBAN_LIVE=1 bash scripts/test-engine.sh --skip-ok
if command -v uv >/dev/null; then (cd engine && uv run --quiet pytest -q tests/test_configure.py); else echo "publish: no uv here; skipping the muster configure tests"; fi

# perl, not sed -i: same syntax on macOS and Linux; keeps the files' formatting.
perl -pi -e "s/\"version\": \"\Q$cur\E\"/\"version\": \"$new\"/" .claude-plugin/plugin.json .codex-plugin/plugin.json package.json
[ "$(jq -r .version .claude-plugin/plugin.json)$(jq -r .version .codex-plugin/plugin.json)$(jq -r .version package.json)" = "$new$new$new" ] || die "version bump failed"
# The engine takes forge's version. Anchored on the key, not the old value: the engine was at 0.1.0 when imported.
perl -pi -e "s/^version: \".*\"\$/version: \"$new\"/" engine/plugin.yaml
perl -pi -e "s/^version = \".*\"\$/version = \"$new\"/" engine/pyproject.toml
[ "$(sed -n 's/^version: "\(.*\)"$/\1/p' engine/plugin.yaml)$(sed -n 's/^version = "\(.*\)"$/\1/p' engine/pyproject.toml)" = "$new$new" ] || die "engine version bump failed"

git commit -q -m "Release v$new" -- .claude-plugin/plugin.json .codex-plugin/plugin.json package.json engine/plugin.yaml engine/pyproject.toml
git tag -a "v$new" -m "v$new"
git push -q --follow-tags origin main
echo "publish: pushed v$new"

if command -v claude >/dev/null; then
  claude plugin marketplace update forge && claude plugin update forge@forge \
    && echo "publish: local install updated — run /reload-plugins (or restart) to load it"
else
  echo "publish: no claude CLI here; run: claude plugin marketplace update forge && claude plugin update forge@forge"
fi
if command -v codex >/dev/null && codex plugin list 2>/dev/null | grep -Eq '^forge@forge[[:space:]]+installed'; then
  src=$(codex plugin marketplace list --json 2>/dev/null | jq -r '.marketplaces[] | select(.name == "forge") | .marketplaceSource.sourceType' 2>/dev/null || true)
  { [ "$src" != git ] || codex plugin marketplace upgrade forge; } && codex plugin add forge@forge >/dev/null \
    && echo "publish: Codex install updated — restart Codex to load it" \
    || echo "publish: Codex refresh failed; run: codex plugin marketplace upgrade forge && codex plugin add forge@forge"
fi
if command -v omp >/dev/null && omp plugin list --json 2>/dev/null | jq -e '.marketplace[]? | select(.id == "forge@forge")' >/dev/null; then
  omp plugin marketplace update forge && omp plugin upgrade forge@forge >/dev/null \
    && echo "publish: omp install updated — restart omp to load it" \
    || echo "publish: omp refresh failed; run: omp plugin marketplace update forge && omp plugin upgrade forge@forge"
fi
