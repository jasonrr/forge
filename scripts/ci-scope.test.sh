#!/usr/bin/env bash
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t
git init -q -b main "$t"
cd "$t"
change() {
  for path in "$@"; do mkdir -p "${path%/*}"; echo x >> "$path"; done
  git add -A
  git commit -qm change
}
change docs/plans/old.md engine/old.py
git checkout -qb pr
full="forge home states browser engine"
expect() {
  local want=$1 got
  shift
  got=$(bash "$here/ci-scope.sh" "$@")
  [ "$got" = "$want" ] || { echo "$*: expected '$want', got '$got'" >&2; exit 1; }
}
check() {
  local want=$1
  shift
  git reset -q --hard main
  change "$@"
  expect "$want" main HEAD
}
check '' docs/decisions/change.md
expect "$full" main HEAD push
expect "$full" main HEAD workflow_dispatch
check forge docs/muster/setup.md
check 'forge home' docs/surfaces.md
check 'forge home' skills/start/SKILL.md
check 'forge home' hooks/track.sh
check 'forge home' multiplexers/herdr.md
check 'home browser' $'home/app/a space\nengine/file.js'
check 'home states browser' home/app/logic.js
check 'home states browser' home/model.js
check home home/app.test.js home/docs/start.md home/AGENTS.md
check 'home states' home/states.test.js
check 'home browser' home/layout-check.mjs
check engine engine/muster/core.py
check 'forge engine' engine/muster/relay.py
check 'forge home engine' engine/tests/contract/inbox/cases.json
check 'forge home engine' engine/tests/contract/hooks/permission-auto.json
check 'forge engine' engine/muster/pi_events.ts
check 'home engine' engine/tests/contract/status/files.json
check 'home states engine' engine/tests/contract/states/rows.json
check 'home browser engine' home/page.js engine/new.py
check "$full" engine/prompts/standards/design.md
check "$full" .github/workflows/ci.yml
check "$full" unknown/file
git reset -q --hard main
git mv engine/old.py docs/moved.md
git commit -qm rename
expect engine main HEAD
change docs/plans/old.md
expect engine main HEAD synchronize true
change docs/plans/new.md
expect '' main HEAD opened true
expect '' main HEAD synchronize true
expect engine main HEAD ready_for_review false
expect engine main HEAD reopened false
expect engine main HEAD
git rm -q docs/plans/new.md
git commit -qm review
expect engine main HEAD synchronize true
expect '' main HEAD ready_for_review false
expect engine main HEAD synchronize false
expect "$full" missing HEAD synchronize true 2>"$t/missing.log"
git checkout -q main
change home/model.js
expect engine main pr # only changes since the merge base
ci="$here/../.github/workflows/ci.yml"
for field in 'types: [opened, synchronize, reopened, ready_for_review]' 'fetch-depth: 0' \
  'github.event.pull_request.base.sha' 'github.event.pull_request.head.sha' \
  'github.event.action || github.event_name' 'part: [layout, interactions]' \
  'node --test home/!(states).test.js' 'github.event.pull_request.draft' "github.event.action == 'ready_for_review'" \
  'bash hooks/standards.test.sh' 'bash hooks/glossary.test.sh'; do
  grep -Fq "$field" "$ci" || { echo "missing $field" >&2; exit 1; }
done
echo "ci-scope.test: ok"
