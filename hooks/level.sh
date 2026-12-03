#!/usr/bin/env bash
# Prints how much an agent decides without the human (ask, auto or yolo) as this repository's main branch has it, or
# nothing. Never the branch's own copy: a branch under review must not raise its own level (issue 191). The dev-loop file
# is the one tracked on main, else the main checkout's untracked one; this folder's, then the repository's, as the hook
# looks for routing. The hook, routing.ts and the skills all run this.
set -uo pipefail
level() { sed -nE 's/^decide: (ask|auto|yolo)$/\1/p' | head -n 1; }
names=".claude/dev-loop.md .claude/tally-dev-loop.md"
if ! common="$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null)"; then # no repository, so no branch
  for f in $names; do [ -f "$f" ] && { level < "$f"; exit 0; }; done
  exit 0
fi
root="$(dirname "$common")"
refs="remotes/origin/main remotes/origin/HEAD remotes/origin/master"
[ -n "$(git remote)" ] || refs="$refs heads/main heads/master" # with a remote, a local main can be any branch
for ref in $refs; do
  base="$(git rev-parse -q --verify "refs/$ref" 2>/dev/null)" && break
done
tracked() { git -C "$root" ls-files --error-unmatch -- ":(icase)$1" >/dev/null 2>&1; } # macOS opens .Claude as .claude
for dir in "$(git rev-parse --show-prefix)" ""; do
  for n in $names; do
    f="$dir$n"
    if [ -n "$base" ] && text="$(git show "$base:$f" 2>/dev/null)"; then level <<< "$text"; exit 0; fi
    tracked "$f" && continue                                              # tracked, but not on main
    [ -L "$root/$dir.claude" ] && tracked "$dir.claude" && continue       # the same, through a tracked link
    [ -f "$root/$f" ] && { level < "$root/$f"; exit 0; }
  done
done
exit 0
