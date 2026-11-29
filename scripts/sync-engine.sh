#!/usr/bin/env bash
# Pull jasonrr/hermes-muster main into engine/ with its history (git subtree, never --squash).
# Run it on a branch. The pull makes a merge commit, so that branch's pull request must be merged
# with a merge commit (gh pr merge --merge): a squash or rebase merge drops the engine's history.
# ENGINE_REMOTE and ENGINE_BRANCH override the source; the test uses them.
set -euo pipefail
cd "$(dirname "$0")/.."
die() { echo "sync-engine: $*" >&2; exit 1; }
remote="${ENGINE_REMOTE:-https://github.com/jasonrr/hermes-muster.git}"
branch="${ENGINE_BRANCH:-main}"
[ -d engine ] || die "no engine/ here; import it first (git subtree add --prefix=engine)"
[ "$(git branch --show-current)" != main ] || die "on main; run this on a branch and merge its pull request with a merge commit"
[ -z "$(git status --porcelain --untracked-files=no)" ] || die "working tree not clean"
before=$(git rev-parse HEAD)
git subtree pull --prefix=engine -m "Sync engine/ from hermes-muster $branch" "$remote" "$branch" \
  || die "the merge stopped. Conflicts: resolve them and git commit, or git merge --abort. 'refusing to merge unrelated histories': the import was squash-merged and the engine's history is gone, so stop and tell the human"
if [ "$(git rev-parse HEAD)" = "$before" ]; then
  echo "sync-engine: engine/ is already current"
else
  echo "sync-engine: pulled $(git rev-list --count "$before"..FETCH_HEAD) commits into engine/; merge this branch's pull request with: gh pr merge --merge"
fi
