#!/usr/bin/env bash
# Prints how much an agent decides without the human (ask, auto or yolo) as this repository's main branch has it, or
# nothing. Never the branch's own copy: a branch under review must not raise its own level (issue 191). The dev-loop file
# is the one tracked on main, else the main checkout's untracked one. The hook, routing.ts and the skills all run this.
set -uo pipefail
base="$(git rev-parse -q --verify origin/main 2>/dev/null || git rev-parse -q --verify origin/HEAD 2>/dev/null)"
root="$PWD"
common="$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null)" && root="$(dirname "$common")"
for f in .claude/dev-loop.md .claude/tally-dev-loop.md; do
  if [ -n "$base" ]; then
    if text="$(git show "$base:$f" 2>/dev/null)"; then break; fi
    git -C "$root" ls-files --error-unmatch -- "$f" >/dev/null 2>&1 && continue # tracked, but not on main
  fi
  if [ -f "$root/$f" ]; then text="$(cat "$root/$f" 2>/dev/null)"; break; fi
done
printf '%s\n' "${text:-}" | sed -nE 's/^decide: (ask|auto|yolo)$/\1/p' | head -n 1
