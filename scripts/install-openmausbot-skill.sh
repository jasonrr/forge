#!/usr/bin/env bash
# Link forge's OpenMausBot skills where a bot loads skills. Idempotent.
#   --pack      required: the coordinator pack, forge-muster and forge-coordinate, into ~/.claude/skills.
#               (the drawing skill moved to https://github.com/jasonrr/show; its install.sh removes the old link.)
#   --into DIR  link into DIR instead: a bot's working folder (.claude/skills, or .agents/skills for a Codex bot).
#   Without --into the pack reaches every bot on this machine that reads ~/.claude/skills, and every Claude Code
#   session there; on a machine where anyone but the operator can write to a bot, use --into for each operator-only bot.
# Run it from the main checkout: a link into a worktree breaks when the worktree is removed.
# A real folder already at a link's name is moved out of the skills folder (or it would load as a second skill), never deleted.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
into="$HOME/.claude/skills"
pack=0
while [ $# -gt 0 ]; do
  case "$1" in
    --pack) pack=1; shift ;;
    --into) into="${2:?install-openmausbot-skill: --into needs a folder}"; shift 2 ;;
    *) echo "install-openmausbot-skill: unknown argument $1" >&2; exit 2 ;;
  esac
done
[ "$pack" = 1 ] || { echo "usage: install-openmausbot-skill.sh --pack [--into <folder>]" >&2; exit 2; }
[ -f "$root/.git" ] && echo "install-openmausbot-skill: warning: linking into a worktree; the link breaks when it is removed. Run it from the main checkout." >&2
mkdir -p "$into"

link() { # link <name> <folder under the checkout>
  local dst="$into/$1" src="$root/$2"
  [ -f "$src/SKILL.md" ] && [ ! -L "$src/SKILL.md" ] || { echo "install-openmausbot-skill: $src/SKILL.md is missing or is a link" >&2; exit 1; }
  if [ -L "$dst" ]; then
    if [ "$(readlink "$dst")" = "$src" ]; then echo "install-openmausbot-skill: $1 already linked"; return 0; fi
    rm "$dst"
  elif [ -e "$dst" ]; then
    mv "$dst" "$(dirname "$into")/$1-skill.bak-$(date +%Y%m%d%H%M%S)-$$"
  fi
  ln -s "$src" "$dst"
  echo "install-openmausbot-skill: $dst -> $src"
}

link forge-muster openmausbot/forge-muster
link forge-coordinate engine/skills/coordinate
command -v muster >/dev/null 2>&1 || echo "install-openmausbot-skill: warning: muster is not on PATH; the pack's skills call it." >&2
