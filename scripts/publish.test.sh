#!/usr/bin/env bash
# Runs publish.sh against a bare origin: production moves to main's commit, only when CI passed and main is ahead of production.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"; root="$here/.."
t="$(mktemp -d "${TMPDIR:-/tmp}/forge.XXXXXX")"; trap 'rm -rf "$t"' EXIT
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t
mkdir "$t/bin"; for c in claude codex omp herdr-app; do printf '#!/bin/sh\nexit 0\n' > "$t/bin/$c"; chmod +x "$t/bin/$c"; done
printf '#!/bin/sh\necho "$*" >> "%s"\n' "$t/codex" > "$t/bin/codex"
printf '#!/bin/sh\necho "$*" >> "%s"\nexit "${MOD_EXIT:-0}"\n' "$t/herdr-app" > "$t/bin/herdr-app"
export PATH="$t/bin:$PATH"

git init -q --bare -b main "$t/origin.git"
git clone -q "$t/origin.git" "$t/w" 2>/dev/null; cd "$t/w"
mkdir -p scripts engine/muster
cp "$here/publish.sh" scripts/publish.sh
printf '#!/usr/bin/env bash\nexit "${CI_EXIT:-0}"\n' > scripts/ci-passed.sh
echo a > engine/muster/runs.py; echo a > engine/muster/core.py; echo a > README
git add -A; git commit -q -m init; git push -q origin HEAD:main HEAD:production

prod() { git -C "$t/origin.git" rev-parse production; }
commit() { echo "$RANDOM" >> "$1"; git add "$1"; git commit -q -m "$1"; }
publish() { bash scripts/publish.sh "$@" >"$t/publish.log" 2>&1; }
refused() {
  local reason=$1 expected=$2; shift 2
  if publish "$@"; then
    echo "publish unexpectedly succeeded: $reason" >&2
    cat "$t/publish.log" >&2
    exit 1
  fi
  if [ "$(prod)" != "$expected" ]; then
    echo "production changed after refusal: $reason" >&2
    cat "$t/publish.log" >&2
    exit 1
  fi
}

commit README; git push -q origin main
publish; [ "$(prod)" = "$(git rev-parse HEAD)" ]
diff -u <(printf '%s\n' 'check herdr/mods/forge-open') "$t/herdr-app"
grep -qx 'plugin list -m forge' "$t/codex" # without -m, codex also reads its remote marketplaces over the network: minutes (2026-12-08)

before=$(prod)
commit README; git push -q origin main
echo dirty >> README
refused "tracked dirt" "$before"
git restore README

echo dirty > untracked
refused "untracked dirt" "$before"
rm untracked

MOD_EXIT=1 refused "mod check" "$before"
CI_EXIT=1 refused "failed CI" "$before"

commit README
refused "main ahead of origin" "$before"
git push -q origin main

rogue=$(git commit-tree 'HEAD^{tree}' -p "$before" -m rogue)
git push -q origin "$rogue:refs/heads/production"
refused "production diverged" "$rogue"
git push -q -f origin "$before:refs/heads/production"

refused "argument" "$before" patch

cd "$root"
jq -e 'has("version") | not' .claude-plugin/plugin.json >/dev/null
jq -e '.plugins[] | select(.name == "forge") | .source == {source: "github", repo: "jasonrr/forge", ref: "production"}' .claude-plugin/marketplace.json >/dev/null
echo "publish.test: ok"
