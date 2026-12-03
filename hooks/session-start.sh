#!/usr/bin/env bash
# SessionStart hook for the forge plugin (Claude Code and Codex). Emits the dev-loop
# routing block ONLY when this repo opted in via .claude/dev-loop.md (or the older
# .claude/tally-dev-loop.md) containing `routing: on` — the file /forge:setup
# writes. Silent everywhere else (it may start the show watcher where that was opted in; see below): consent lives in the repo, not the install.
set -euo pipefail

# Claude Code sets CLAUDE_PROJECT_DIR; Codex runs plugin hooks in the session's cwd,
# which may be a subdirectory. Look in the start dir first, then the git toplevel;
# the first dev-loop.md / tally-dev-loop.md that is a regular file decides.
start="${CLAUDE_PROJECT_DIR:-$PWD}"
top="$(git -C "$start" rev-parse --show-toplevel 2>/dev/null || true)"
cfg=""
for d in "$start" "$top"; do
  [ -n "$d" ] || continue
  for n in dev-loop.md tally-dev-loop.md; do
    if [ -f "$d/.claude/$n" ]; then cfg="$d/.claude/$n"; break 2; fi
  done
done
# The show watcher (show/show.mjs watch) shows other machines' show pages in local windows. Only on the machine that
# opted in (scripts/install-herdr-mod.sh --watch); detached with every fd closed, so it never holds up or adds output.
show_mjs="$(dirname "$(readlink -f "$0" 2>/dev/null || echo "$0")")/../show/show.mjs"
# node from the PATH show.js uses (Homebrew, ~/.local/bin), appended so an inherited PATH still wins.
p="$PATH:${HOME:-}/.local/bin:/opt/homebrew/bin:/usr/local/bin"
if [ -f "${FORGE_SHOW_DIR:-${HOME:-}/.cache/forge/show}/watch-on" ] && PATH="$p" command -v node >/dev/null 2>&1; then
  ( PATH="$p" node "$show_mjs" watch --ensure </dev/null >/dev/null 2>&1 & )
fi
if [ -z "$cfg" ] || ! grep -q '^routing: on$' "$cfg" 2>/dev/null; then
  exit 0
fi

# routing.md is the single copy of the block; JSON-escape it for additionalContext.
ctx="$(awk '{ gsub(/\r/, ""); gsub(/\\/, "\\\\"); gsub(/"/, "\\\""); gsub(/\t/, "\\t"); printf "%s\\n", $0 }' "$(dirname "$(readlink -f "$0" 2>/dev/null || echo "$0")")/routing.md")"
# The repo's level (docs/decisions/2026-12-01-decide-together.md): one line after the block, only for auto or yolo.
level="$(cd "$start" && bash "$(dirname "$(readlink -f "$0" 2>/dev/null || echo "$0")")/level.sh" || true)"
case "$level" in auto|yolo) ctx="${ctx}This repository's level is ${level}.\\n" ;; esac
printf '{"hookSpecificOutput":{"hookEventName":"SessionStart","additionalContext":"%s"}}\n' "$ctx"
