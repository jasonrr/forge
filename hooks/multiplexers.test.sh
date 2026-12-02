#!/usr/bin/env bash
# Each multiplexer's commands live in one file under multiplexers/ with the same headings, and the skills
# listed in SKILLS carry the pointer sentence; they and the skills in CLEAN carry none of those commands. Run from anywhere.
set -euo pipefail
cd "$(dirname "$0")/.."
ADAPTERS=(herdr-app herdr orca)
SKILLS=(plan start shelve review-branch)
CLEAN=(build)
HEADINGS=("## Detect" "## Open work" "## Return address" "## Close" "## One check")
SUBS=("### Checkout" "### Agent" "### A space you opened" "### The space you are in")
POINTER='**Multiplexer.** Read `multiplexers/README.md` in this plugin (`../../multiplexers/README.md` relative to the directory this SKILL.md is in) and do its Detect: it names the multiplexer this session is in, or none, and that multiplexer'"'"'s file.'
FORBIDDEN='(^|[^A-Za-z0-9_/.-])(hc|herdr|herdr-app|orca) (ls|get|run|send|wait|read|kill|rm|do|status|agent|pane|tab|worktree|workspace|terminal|orchestration|repo) |`(hc|herdr|herdr-app|orca) |HC_TERMINAL_ID|HERDR_ENV|HERDR_PANE_ID|ORCA_TERMINAL_HANDLE'
fail() { echo "multiplexers.test.sh: $*" >&2; exit 1; }
[ -f multiplexers/README.md ] || fail "missing multiplexers/README.md"
last=0
for name in "${ADAPTERS[@]}"; do
  f="multiplexers/$name.md"
  [ -f "$f" ] || fail "missing $f"
  prev=0
  for h in "${HEADINGS[@]}" "${SUBS[@]}"; do
    n=$(grep -cxF -- "$h" "$f" || true)
    [ "$n" = 1 ] || fail "$f: heading '$h' appears $n times, want 1"
  done
  for h in "${HEADINGS[@]}"; do
    at=$(grep -nxF -- "$h" "$f" | cut -d: -f1)
    [ "$at" -gt "$prev" ] || fail "$f: heading '$h' is out of order"
    prev=$at
  done
  at=$(grep -nF -- "\`multiplexers/$name.md\`" multiplexers/README.md | head -1 | cut -d: -f1)
  [ -n "$at" ] || fail "multiplexers/README.md does not name \`multiplexers/$name.md\`"
  [ "$at" -gt "$last" ] || fail "multiplexers/README.md lists $name out of order"
  last=$at
done
for f in multiplexers/*.md; do
  name=$(basename "$f" .md)
  [ "$name" = README ] && continue
  case " ${ADAPTERS[*]} " in *" $name "*) ;; *) fail "$f is not in ADAPTERS" ;; esac
done
for name in "${SKILLS[@]+"${SKILLS[@]}"}"; do
  f="skills/$name/SKILL.md"
  grep -qF -- "$POINTER" "$f" || fail "$f lacks the pointer sentence"
done
for name in "${SKILLS[@]+"${SKILLS[@]}"}" "${CLEAN[@]+"${CLEAN[@]}"}"; do
  f="skills/$name/SKILL.md"
  if grep -nE -- "$FORBIDDEN" "$f"; then fail "$f names a multiplexer command or variable (above): move it to multiplexers/"; fi
done
echo "multiplexers.test.sh: OK"
