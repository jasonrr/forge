#!/usr/bin/env bash
# Each multiplexer's commands live in one file under multiplexers/ with the same headings, and the skills
# listed in SKILLS carry the pointer sentence; they and the skills in CLEAN carry none of those commands. Run from anywhere.
set -euo pipefail
cd "$(dirname "$0")/.."
ADAPTERS=(herdr-app herdr orca relay tmux)
SKILLS=(plan start pause review-branch brainstorm debug)
CLEAN=(build update)
HEADINGS=("## Detect" "## Open work" "## Return address" "## Close" "## One check")
SUBS=("### Checkout" "### Agent" "### A space you opened" "### The space you are in")
POINTER='**Multiplexer.** Read `multiplexers/README.md` in this plugin (`../../multiplexers/README.md` relative to the directory this SKILL.md is in) and do its Detect: it names the multiplexer this session is in, or none, and that multiplexer'"'"'s file.'
FORBIDDEN='(^|[^A-Za-z0-9_/.-])(hc|herdr|herdr-app|orca|tmux) (ls|get|run|send|wait|read|kill|rm|do|status|agent|pane|tab|worktree|workspace|terminal|orchestration|repo) |`(hc|herdr|herdr-app|orca|tmux) |muster relay track|MUSTER_RELAY|HC_TERMINAL_ID|HERDR_ENV|HERDR_PANE_ID|ORCA_TERMINAL_HANDLE'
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
# Track is optional (as Reviewers is): at most once in a file, and the Herdr desktop app has it, with the paragraph a skill needs to dispatch into a worktree that exists.
for name in "${ADAPTERS[@]}"; do
  n=$(grep -cxF -- "## Track" "multiplexers/$name.md" || true)
  [ "$n" -le 1 ] || fail "multiplexers/$name.md: heading '## Track' appears $n times, want 0 or 1"
done
[ "$(grep -cxF -- "## Track" multiplexers/herdr-app.md || true)" = 1 ] || fail "multiplexers/herdr-app.md lacks '## Track'"
grep -qF -- 'forge.track=' multiplexers/herdr-app.md || fail "multiplexers/herdr-app.md: Track does not set the forge.track label"
herdr_track=$(sed -n '/^## Track$/,/^## /p' multiplexers/herdr-app.md)
relay_track=$(sed -n '/^## Track$/,/^## /p' multiplexers/relay.md)
for name in herdr orca; do
  native_track=$(sed -n '/^## Track$/,/^## /p' "multiplexers/$name.md")
  grep -qF -- '`--bind`' <<<"$native_track" || fail "$name: missing native bind"
  grep -qF -- 'git rev-parse --show-toplevel' <<<"$native_track" || fail "$name: missing main return"
done
return_root='common=$(git rev-parse --path-format=absolute --git-common-dir) && ROOT=$(dirname "$common") &&'
grep -qF -- "$return_root "'path="$ROOT"' <<<"$herdr_track" || fail "multiplexers/herdr-app.md: Track return does not resolve the main checkout"
grep -qF -- "$return_root "'muster relay track "$MUSTER_RELAY" --cwd "$ROOT"' <<<"$relay_track" || fail "multiplexers/relay.md: Track return does not resolve the main checkout"
for name in "${ADAPTERS[@]}"; do
  [ "$(grep -cF -- "From a skill that is already in the track's worktree:" "multiplexers/$name.md" || true)" = 1 ] || fail "multiplexers/$name.md: Checkout needs one paragraph for a worktree that exists"
done
grep -qF -- '**Track**, optional,' multiplexers/README.md || fail "multiplexers/README.md does not describe Track"
# Orca's native launch must take a resolved model for every supported kind, or keep its default.
orca_agent=$(sed -n '/^### Agent$/,/^## /p' multiplexers/orca.md)
for kind in claude codex pi omp; do
  grep -qF -- "\`$kind\`" <<<"$orca_agent" || fail "multiplexers/orca.md: missing model kind $kind"
done
grep -qF -- 'add `--model <resolved-model>` for any of the four kinds' <<<"$orca_agent" || fail "multiplexers/orca.md: resolved model must apply to every supported kind"
grep -qF -- 'with no resolved model, omit `--model`' <<<"$orca_agent" || fail "multiplexers/orca.md: missing unmapped default"
grep -qF -- 'same model' <<<"$orca_agent" || fail "multiplexers/orca.md: retry must keep model"
for needle in 'tmux.py pair ' 'launch-worker' 'harness.py report' 'forge_return_address'; do
  grep -qF -- "$needle" multiplexers/tmux.md || fail "multiplexers/tmux.md: missing $needle"
done
for f in herdr-app herdr orca; do
  for needle in 'harness.py report' 'forge_return_address'; do
    grep -qF -- "$needle" multiplexers/$f.md || fail "multiplexers/$f.md: missing $needle"
  done
done
PYTHONDONTWRITEBYTECODE=1 python3 multiplexers/tmux_test.py
PYTHONDONTWRITEBYTECODE=1 python3 multiplexers/harness_test.py
node --test multiplexers/tmux-settlement.test.mjs
bash multiplexers/codex-start.test.sh
echo "multiplexers.test.sh: OK"
