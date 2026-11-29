#!/usr/bin/env bash
# Runs sync-engine.sh against two throwaway repositories: an upstream, and a repository laid out like this one.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
t="$(mktemp -d)"; trap 'rm -rf "$t"' EXIT
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t
git init -q -b main "$t/up"; echo one > "$t/up/a.txt"
git -C "$t/up" add a.txt; git -C "$t/up" commit -q -m "up one"
git init -q -b main "$t/repo"; mkdir "$t/repo/scripts"; cp "$here/sync-engine.sh" "$t/repo/scripts/"
git -C "$t/repo" add scripts; git -C "$t/repo" commit -q -m base
run() { (cd "$t/repo" && ENGINE_REMOTE="$t/up" bash scripts/sync-engine.sh 2>&1); }
refuses() { local out; if out=$(run); then echo "expected a refusal: $out" >&2; exit 1; fi
  echo "$out" | grep -q "$1" || { echo "wrong refusal: $out" >&2; exit 1; }; }
refuses "no engine/"
(cd "$t/repo" && git subtree add --prefix=engine "$t/up" main >/dev/null 2>&1)
refuses "on main"
git -C "$t/repo" checkout -q -b chore/sync
out=$(run); echo "$out" | grep -q "already current"
echo two > "$t/up/b.txt"; git -C "$t/up" add b.txt; git -C "$t/up" commit -q -m "up two"
out=$(run); echo "$out" | grep -q "pulled 1 commits"
[ "$(cat "$t/repo/engine/b.txt")" = two ]
git -C "$t/repo" merge-base --is-ancestor "$(git -C "$t/up" rev-parse HEAD)" HEAD  # history kept, not squashed
[ "$(git -C "$t/repo" rev-list --count --min-parents=2 HEAD)" = 2 ]                 # the add and the pull are merges
echo dirty >> "$t/repo/engine/a.txt"; refuses "not clean"
echo "sync-engine.test: ok"
