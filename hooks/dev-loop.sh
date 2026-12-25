#!/usr/bin/env bash
# Prints the dev-loop file (.claude/dev-loop.md, else the older .claude/tally-dev-loop.md) as this repository's main branch
# has it, or nothing. Never the branch's own copy: a branch under review must not raise its own mode (issue 191). It is the
# one tracked on main, else the main checkout's untracked one; this folder's, then the repository's. The session hook,
# routing.ts, the skills and Home all run this and take the lines they need. Home sends this text to other machines, so it
# must not use $0 or any file beside it.
set -uo pipefail
names=".claude/dev-loop.md .claude/tally-dev-loop.md"
text() { LC_ALL=C tr -d '\r'; } # a CRLF file reads the same for every caller; LC_ALL=C: tr stops at a byte that is not UTF-8
if ! common="$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null)"; then
  # Only "no repository here" means no branch. Any other failure (another user owns the checkout) says nothing about whose file this is.
  case "$(LC_ALL=C git rev-parse --git-dir 2>&1)" in *"not a git repository (or any"*) ;; *) exit 0 ;; esac
  for f in $names; do [ -f "$f" ] && { text 2>/dev/null < "$f"; exit 0; }; done
  exit 0
fi
root="$(dirname "$common")"
# Not a linked worktree: git knows the folder itself (a submodule's git folder is elsewhere).
[ "$(git rev-parse --path-format=absolute --git-dir)" = "$common" ] && root="$(git rev-parse --show-toplevel 2>/dev/null || echo "$root")"
refs="remotes/origin/main remotes/origin/HEAD remotes/origin/master remotes/upstream/main remotes/upstream/HEAD remotes/upstream/master" # no other remote: it can be a contributor's fork
[ -n "$(git for-each-ref --count=1 refs/remotes)" ] || refs="$refs heads/main heads/master heads/$(git config init.defaultBranch)" # once anything is fetched, a local main can be any branch
for ref in $refs; do
  base="$(git rev-parse -q --verify "refs/$ref" 2>/dev/null)" && break
done
if [ "${1:-}" = --base ]; then
  [ -n "${base:-}" ] && printf 'refs/%s\n' "$ref"
  exit 0
fi
tracked() { git -C "$root" ls-files --error-unmatch -- ":(icase)$1" >/dev/null 2>&1; } # macOS opens .Claude as .claude
for dir in "$(git rev-parse --show-prefix)" ""; do
  for n in $names; do
    f="$dir$n"
    if [ -n "$base" ]; then
      blob="$(git cat-file --follow-symlinks --batch-check='%(objecttype) %(objectname)' <<< "$base:$f" 2>/dev/null)"
      case "$blob" in "blob "*)
        case "${1:-}" in
          --source) printf 'refs/%s:%s\n' "$ref" "$f" ;;
          --raw) exec git cat-file blob "${blob#blob }" ;;
          *) git cat-file blob "${blob#blob }" | text ;;
        esac
        exit 0 ;;
      esac
      # A missing object looks like an absent path to cat-file. Home must not offer a blank edit.
      if [ "${1:-}" = --source ]; then
        entry="$(git ls-tree "$base" -- "$f")" || exit 1
        [ -z "$entry" ] || exit 1
      fi
    fi
    tracked "$f" && continue                                              # tracked, but not on main
    [ -L "$root/$dir.claude" ] && tracked "$dir.claude" && continue       # the same, through a tracked link
    if [ -f "$root/$f" ]; then
      case "${1:-}" in
        --source) printf ':%s\n' "$f" ;;
        --raw) exec cat "$root/$f" ;;
        *) text 2>/dev/null < "$root/$f" ;;
      esac
      exit 0
    fi
  done
done
[ "${1:-}" != --raw ]
