#!/usr/bin/env bash
# SessionStart hook for the forge plugin (Claude Code and Codex). Emits the dev-loop
# routing block ONLY when this repo opted in via .claude/dev-loop.md (or the older
# .claude/tally-dev-loop.md) containing `routing: on` — the file /forge:setup
# writes. Silent everywhere else: consent lives in the repo, not the install.
set -euo pipefail

here="$(dirname "$(readlink -f "$0" 2>/dev/null || echo "$0")")"
# Claude Code sets CLAUDE_PROJECT_DIR; Codex runs plugin hooks in the session's cwd, which may be a subdirectory.
start="${CLAUDE_PROJECT_DIR:-$PWD}"
# The one reader of the dev-loop file (docs/decisions/2026-12-03-one-dev-loop-reader.md).
settings="$(cd "$start" 2>/dev/null && bash "$here/dev-loop.sh" || true)"
grep -q '^routing: on$' <<< "$settings" || exit 0

# routing.md is the single copy of the block; JSON-escape it for additionalContext.
ctx="$(awk '{ gsub(/\r/, ""); gsub(/\\/, "\\\\"); gsub(/"/, "\\\""); gsub(/\t/, "\\t"); printf "%s\\n", $0 }' "$here/routing.md")"
# The repo's mode (docs/decisions/2026-12-01-decide-together.md): one line after the block, only for auto or yolo.
mode="$(grep -m1 '^mode: ' <<< "$settings" || true)"
case "$mode" in "mode: auto"|"mode: yolo") ctx="${ctx}This repository's mode is ${mode#mode: }.\\n" ;; esac
printf '{"hookSpecificOutput":{"hookEventName":"SessionStart","additionalContext":"%s"}}\n' "$ctx"
