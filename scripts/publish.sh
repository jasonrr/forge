#!/usr/bin/env bash
# Release forge: move the production branch to main's newest commit, then refresh the local Claude Code, Codex and omp installs.
# CI tested that commit (.github/workflows/ci.yml). Only what CI cannot run runs here: the mod check, and the live Hermes cases.
# Usage: scripts/publish.sh
set -euo pipefail
cd "$(dirname "$0")/.."
die() { echo "publish: $*" >&2; exit 1; }

[ $# = 0 ] || die "it takes no arguments: a release is a commit, not a version number"
[ "$(git branch --show-current)" = main ] || die "not on main"
[ -z "$(git status --porcelain)" ] || die "working tree not clean"
git fetch -q origin main production
sha=$(git rev-parse HEAD)
[ "$sha" = "$(git rev-parse origin/main)" ] || die "main is not at origin/main; pull or push first"
git merge-base --is-ancestor origin/production "$sha" || die "production has commits main does not"

bash scripts/ci-passed.sh "$sha"
if command -v herdr-app >/dev/null; then herdr-app check herdr/mods/forge; herdr-app check herdr/mods/forge-show; else echo "publish: no herdr-app here; skipping the mod check"; fi
# About 5 minutes, so only when the code that talks to Hermes changed since the last release (engine/AGENTS.md).
git diff --quiet origin/production "$sha" -- engine/muster/files_backend.py engine/muster/core.py engine/tests/test_kanban_contract.py \
  || KANBAN_LIVE=1 bash scripts/test-engine.sh --skip-ok tests/test_kanban_contract.py

git push -q origin "$sha:refs/heads/production" # never forced: GitHub refuses a move that is not a fast-forward
echo "publish: production is at ${sha:0:12}"

if command -v claude >/dev/null; then
  claude plugin marketplace update forge && claude plugin update forge@forge \
    && echo "publish: local install updated — run /reload-plugins (or restart) to load it"
else
  echo "publish: no claude CLI here; run: claude plugin marketplace update forge && claude plugin update forge@forge"
fi
if command -v codex >/dev/null && codex plugin list -m forge 2>/dev/null | grep -Eq '^forge@forge[[:space:]]+installed'; then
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
