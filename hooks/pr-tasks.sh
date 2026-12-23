#!/usr/bin/env bash
# The task boxes in the body of this branch's open pull request. Run from inside the repository.
#   pr-tasks.sh            prints the boxes that are not ticked; nothing when all are
#   pr-tasks.sh tick <n>   ticks the box of task T<n>
# Exits 1, with nothing written, when the body cannot be read. An agent must not read the body and write it back
# itself: `gh pr view` prints a hint for agents on stderr, and many shell tools merge that into the text (issue 878).
set -euo pipefail
die() { echo "pr-tasks.sh: $*" >&2; exit 1; }
case "$#:${1:-}" in
  0:) n= ;;
  2:tick) n=$2; case "$n" in ''|*[!0-9]*) die "the task is a number, not '$n'" ;; esac ;;
  *) die "usage: pr-tasks.sh [tick <n>]" ;;
esac
branch=$(git branch --show-current)
[ -n "$branch" ] || die "no branch is checked out"
list=$(gh pr list --head "$branch" --state open --json number,body,isCrossRepository,headRefOid) || die "gh could not read the pull request of $branch"
# --head knows only the branch's name, so a stranger's fork can be in the list. A fork's pull request is this branch's
# only when its last commit is in this branch (a person who works from their own fork).
own=$(jq -c --arg mine "$(git rev-list -n 500 HEAD)" 'map(select((.isCrossRepository | not) or (.headRefOid as $o | $mine | contains($o)))) | sort_by(.isCrossRepository)[0] // empty' <<< "$list") || die "jq could not read what gh printed"
[ -n "$own" ] || die "$branch has no open pull request here (a fork's counts only when its last commit is in this branch: pull first)"
pr=$(jq -r .number <<< "$own")
body=$(jq -r .body <<< "$own")
[ -n "$body" ] || die "the body of pull request $pr is empty"
if [ -z "$n" ]; then
  grep '^- \[ \]' <<< "$body" || true
elif grep -q "^- \[ \] T$n " <<< "$body"; then
  sed "s/^- \[ \] T$n /- [x] T$n /" <<< "$body" | gh pr edit "$pr" --body-file -
else
  grep -q "^- \[[xX]\] T$n " <<< "$body" || die "pull request $pr has no box for T$n"
fi
