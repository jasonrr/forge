#!/usr/bin/env bash
# Runs publish.sh against a bare origin: production moves to main's commit, only when CI passed and main is ahead of production.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"; root="$here/.."
t="$(mktemp -d "${TMPDIR:-/tmp}/forge.XXXXXX")"; trap 'rm -rf "$t"' EXIT
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t
mkdir "$t/bin"; for c in claude codex omp herdr-app; do printf '#!/bin/sh\nexit 0\n' > "$t/bin/$c"; chmod +x "$t/bin/$c"; done
printf '#!/bin/sh\necho "$*" >> "%s"\n' "$t/codex" > "$t/bin/codex"
export PATH="$t/bin:$PATH" REC="$t/rec"

git init -q --bare -b main "$t/origin.git"
git clone -q "$t/origin.git" "$t/w" 2>/dev/null; cd "$t/w"
mkdir -p scripts engine/muster
cp "$here/publish.sh" scripts/publish.sh
printf '#!/usr/bin/env bash\nexit "${CI_EXIT:-0}"\n' > scripts/ci-passed.sh
printf '#!/usr/bin/env bash\necho "$KANBAN_LIVE $*" > "$REC"\n' > scripts/test-engine.sh
echo a > engine/muster/files_backend.py; echo a > engine/muster/core.py; echo a > README
git add -A; git commit -q -m init; git push -q origin HEAD:main HEAD:production

prod() { git -C "$t/origin.git" rev-parse production; }
commit() { echo "$RANDOM" >> "$1"; git add "$1"; git commit -q -m "$1"; }
publish() { bash scripts/publish.sh "$@" >/dev/null 2>&1; }

commit README; git push -q origin main; rm -f "$REC"
publish; [ "$(prod)" = "$(git rev-parse HEAD)" ]; [ ! -e "$REC" ]
grep -qx 'plugin list -m forge' "$t/codex" # without -m, codex also reads its remote marketplaces over the network: minutes (2026-12-08)

commit engine/muster/core.py; git push -q origin main
publish; [ "$(prod)" = "$(git rev-parse HEAD)" ]
[ "$(cat "$REC")" = "1 --skip-ok tests/test_kanban_contract.py" ]

before=$(prod)
commit README; git push -q origin main
! CI_EXIT=1 publish; [ "$(prod)" = "$before" ]

commit README
! publish; [ "$(prod)" = "$before" ]
git push -q origin main

rogue=$(git commit-tree 'HEAD^{tree}' -p "$before" -m rogue)
git push -q origin "$rogue:refs/heads/production"
! publish; [ "$(prod)" = "$rogue" ]
git push -q -f origin "$before:refs/heads/production"

! publish patch; [ "$(prod)" = "$before" ]

cd "$root"
jq -e 'has("version") | not' .claude-plugin/plugin.json >/dev/null
jq -e '.plugins[] | select(.name == "forge") | .source == {source: "github", repo: "jasonrr/forge", ref: "production"}' .claude-plugin/marketplace.json >/dev/null
echo "publish.test: ok"
