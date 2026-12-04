#!/usr/bin/env bash
# SessionStart hook for the forge plugin (Claude Code and Codex). Emits the dev-loop
# routing block ONLY when this repo opted in via .claude/dev-loop.md (or the older
# .claude/tally-dev-loop.md) containing `routing: on` — the file /forge:setup
# writes. Silent everywhere else (it may start the show watcher where that was opted in; see below): consent lives in the repo, not the install.
set -euo pipefail

here="$(dirname "$(readlink -f "$0" 2>/dev/null || echo "$0")")"
# Claude Code sets CLAUDE_PROJECT_DIR; Codex runs plugin hooks in the session's cwd, which may be a subdirectory.
start="${CLAUDE_PROJECT_DIR:-$PWD}"
# The one reader of the dev-loop file (docs/decisions/2026-12-03-one-dev-loop-reader.md).
settings="$(cd "$start" 2>/dev/null && bash "$here/dev-loop.sh" || true)"
# The show watcher (show/show.mjs watch) shows other machines' show pages in local windows. Only on the machine that
# opted in (scripts/install-herdr-mod.sh --watch); detached with every fd closed, so it never holds up or adds output.
show_mjs="$here/../show/show.mjs"
# node from the PATH show.js uses (Homebrew, ~/.local/bin), appended so an inherited PATH still wins.
p="$PATH:${HOME:-}/.local/bin:/opt/homebrew/bin:/usr/local/bin"
if [ -f "${FORGE_SHOW_DIR:-${HOME:-}/.cache/forge/show}/watch-on" ] && PATH="$p" command -v node >/dev/null 2>&1; then
  ( PATH="$p" node "$show_mjs" watch --ensure </dev/null >/dev/null 2>&1 & )
fi
grep -q '^routing: on$' <<< "$settings" || exit 0

# routing.md is the single copy of the block; JSON-escape it for additionalContext.
ctx="$(awk '{ gsub(/\r/, ""); gsub(/\\/, "\\\\"); gsub(/"/, "\\\""); gsub(/\t/, "\\t"); printf "%s\\n", $0 }' "$here/routing.md")"
# The repo's level (docs/decisions/2026-12-01-decide-together.md): one line after the block, only for auto or yolo.
level="$(grep -m1 '^decide: ' <<< "$settings" || true)"
case "$level" in "decide: auto"|"decide: yolo") ctx="${ctx}This repository's level is ${level#decide: }.\\n" ;; esac
printf '{"hookSpecificOutput":{"hookEventName":"SessionStart","additionalContext":"%s"}}\n' "$ctx"
