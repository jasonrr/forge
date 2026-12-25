#!/usr/bin/env bash
# Each multiplexer's commands live in one file under multiplexers/ with the same headings, and the skills
# listed in SKILLS carry the pointer sentence; they and the skills in CLEAN carry none of those commands. Run from anywhere.
set -euo pipefail
cd "$(dirname "$0")/.."
ADAPTERS=(herdr-app herdr orca rex relay tmux)
SKILLS=(plan start pause review-branch brainstorm debug terminal)
CLEAN=(build update)
HEADINGS=("## Detect" "## Open work" "## Return address" "## Close" "## One check")
SUBS=("### Checkout" "### Agent" "### A space you opened" "### The space you are in")
POINTER='**Multiplexer.** Read `multiplexers/README.md` in this plugin (`../../multiplexers/README.md` relative to the directory this SKILL.md is in) and do its Detect: it names the multiplexer this session is in, or none, and that multiplexer'"'"'s file.'
FORBIDDEN='(^|[^A-Za-z0-9_/.-])(hc|herdr|herdr-app|orca|rex|tmux) (ls|get|run|send|wait|read|kill|rm|do|status|agent|pane|tab|worktree|workspace|terminal|orchestration|repo) |`(hc|herdr|herdr-app|orca|rex|tmux) |muster relay track|MUSTER_RELAY|HC_TERMINAL_ID|HERDR_ENV|HERDR_PANE_ID|ORCA_TERMINAL_HANDLE|REX_BLOCK'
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
  case "$name" in README|AGENTS|CLAUDE) continue ;; esac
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
for name in herdr orca tmux rex; do
  grep -qF 'hooks/tracking.sh' "multiplexers/$name.md" || fail "multiplexers/$name.md: Track lacks tracking helper"
done
for name in herdr orca rex; do
  native_track=$(sed -n '/^## Track$/,/^## /p' "multiplexers/$name.md")
  grep -qF -- '`--bind`' <<<"$native_track" || fail "$name: missing native bind"
  grep -qF -- 'git rev-parse --show-toplevel' <<<"$native_track" || fail "$name: missing main return"
done
return_root='common=$(git rev-parse --path-format=absolute --git-common-dir) && ROOT=$(dirname "$common") &&'
grep -qF -- "$return_root "'tree="$ROOT"' <<<"$herdr_track" || fail "multiplexers/herdr-app.md: Track return does not resolve the main checkout"
grep -qF -- "$return_root "'muster relay track "$MUSTER_RELAY" --cwd "$ROOT"' <<<"$relay_track" || fail "multiplexers/relay.md: Track return does not resolve the main checkout"
# An agent's shell tool may be zsh, where these names are tied or read-only: `path=` empties PATH, `status=` is an error (#889).
tied='(path|cdpath|fpath|manpath|mailpath|module_path|fignore|psvar|status|argv|pipestatus)'
ZSH_TIED="(^|[^A-Za-z0-9_./\$?&-])$tied\\+?=|(^|[^A-Za-z0-9_-])(for|read -r( [a-z_]+)*) $tied( in |;|$)|^ *local ([^;]* )?$tied( |;|$)"
for bad in 'path=1' 'x && status=$?' 'path+=(x)' 'for path in a b; do' 'read -r a status' '  local a=1 path'; do
  grep -qE -- "$ZSH_TIED" <<<"$bad" || fail "the zsh name check misses: $bad"
done
for good in 'tree=1' '--arg path "$tree"' '"forge.track=$tree"' 'runs?status=success&path=x' 'the local path of it' 'read the status'; do
  ! grep -qE -- "$ZSH_TIED" <<<"$good" || fail "the zsh name check refuses: $good"
done
hits=$(grep -rnE --include='*.md' -- "$ZSH_TIED" multiplexers skills engine/skills) || [ $? = 1 ] || fail "the zsh name check could not read its folders"
[ -z "$hits" ] || fail "a variable that is special in zsh is assigned: use another name
$hits"
for name in "${ADAPTERS[@]}"; do
  [ "$(grep -cF -- "From a skill that is already in the track's worktree:" "multiplexers/$name.md" || true)" = 1 ] || fail "multiplexers/$name.md: Checkout needs one paragraph for a worktree that exists"
done
grep -qF -- '**Track**, optional,' multiplexers/README.md || fail "multiplexers/README.md does not describe Track"
# A command that needs the person at a terminal (design docs/decisions/2026-12-25-person-runs-a-command.md): every
# multiplexer file has its own lines under the same heading, and skills/terminal/SKILL.md holds the steps.
grep -qF -- '**A command for the person**' multiplexers/README.md || fail "multiplexers/README.md does not describe A command for the person"
for name in "${ADAPTERS[@]}"; do
  [ "$(grep -cxF -- '## A command for the person' "multiplexers/$name.md" || true)" = 1 ] || fail "multiplexers/$name.md: heading '## A command for the person' is not there once"
done
# A Claude started at auto or yolo is told so (#880): one rule in the README, and each multiplexer that starts agents names it.
grep -qxF -- '## Claude at auto or yolo' multiplexers/README.md || fail "multiplexers/README.md lacks '## Claude at auto or yolo'"
grep -qF -- 'FORGE_NEVER_ASK=1' multiplexers/README.md || fail "multiplexers/README.md: missing FORGE_NEVER_ASK=1"
for f in README rex; do
  grep -qF -- 'When `$REX_BLOCK` is set and Rex is not proved, work in this session' "multiplexers/$f.md" \
    || fail "multiplexers/$f.md: an unproved Rex block must work in this session"
done
grep -qF -- "the block's own program" multiplexers/rex.md || fail "multiplexers/rex.md: Detect does not say which agent is detected"
for f in herdr-app herdr orca rex tmux; do
  grep -qF -- 'Claude at auto or yolo' "multiplexers/$f.md" || fail "multiplexers/$f.md: does not name Claude at auto or yolo"
done
# Orca's native launch must take a resolved model for every supported kind, or keep its default.
orca_agent=$(sed -n '/^### Agent$/,/^## /p' multiplexers/orca.md)
for kind in claude codex pi omp; do
  grep -qF -- "\`$kind\`" <<<"$orca_agent" || fail "multiplexers/orca.md: missing model kind $kind"
done
grep -qF -- 'add `--model <resolved-model>` for claude, pi or omp' <<<"$orca_agent" || fail "multiplexers/orca.md: resolved model must apply to claude, pi and omp"
grep -qF -- 'codex-start.sh" codex --dangerously-bypass-approvals-and-sandbox' <<<"$orca_agent" || fail "multiplexers/orca.md: Codex must start with its own server"
grep -qF -- 'with no resolved model, omit `--model`' <<<"$orca_agent" || fail "multiplexers/orca.md: missing unmapped default"
grep -qF -- 'same model' <<<"$orca_agent" || fail "multiplexers/orca.md: retry must keep model"
for needle in 'tmux.py pair ' 'launch-worker' 'harness.py report' 'forge_return_address' 'codex-start.sh' 'harness.py address codex'; do
  grep -qF -- "$needle" multiplexers/tmux.md || fail "multiplexers/tmux.md: missing $needle"
done
for f in herdr-app herdr orca rex; do
  for needle in 'harness.py report' 'forge_return_address'; do
    grep -qF -- "$needle" multiplexers/$f.md || fail "multiplexers/$f.md: missing $needle"
  done
done
# A Codex that forge starts runs codex-start.sh, and a codex dispatcher's report is never typed.
for f in herdr-app herdr orca rex; do
  for needle in 'multiplexers/codex-start.sh' 'harness.py address codex'; do
    grep -qF -- "$needle" multiplexers/$f.md || fail "multiplexers/$f.md: missing $needle"
  done
done
! grep -n 'hc send <dispatcher-terminal>' multiplexers/herdr-app.md || fail "multiplexers/herdr-app.md: a typed report is back"
! grep -nE 'herdr agent prompt <dispatcher-pane-id>|orca orchestration send' multiplexers/herdr.md multiplexers/orca.md || fail "a typed Codex-dispatcher report is back"
# A tool of a Codex with its own app-server (codex-start.sh, or the engine) runs under that server: Track's owner walk passes exactly that hop.
(
  eval "$(sed -n '/^forge_track_owner() {$/,/^}$/p' multiplexers/herdr-app.md)"
  ps() { local pid; for pid; do :; done; case "$*" in
    *args=*) awk -v p="$pid" '$1 == p { $1 = $2 = $3 = ""; sub(/^ +/, ""); print }' <<<"$TABLE" ;;
    *) awk -v p="$pid" '$1 == p { print $2, $3 }' <<<"$TABLE" ;; esac; }
  for server in 'codex app-server --listen unix:///tmp/fcx.Ab12Cd/s' \
      'codex app-server -c a b="c d" --listen unix:///tmp/fcx.Ab12Cd/s' \
      'codex app-server --listen unix:///tmp/muster-501-ab12cd34/codex-0123456789abcdef.sock'; do
    TABLE="300 200 bash bash
200 100 /opt/homebrew/bin/codex $server
100 1 /opt/homebrew/bin/codex codex --remote unix:///tmp/fcx.Ab12Cd/s"
    forge_track_owner 300 100 || fail "herdr-app.md Track: a tool under the Codex's own app-server is refused ($server)"
  done
  server='codex app-server --listen unix:///tmp/fcx.Ab12Cd/s'
  for other in 'codex app-server --listen unix:///tmp/shared/s' 'codex app-server --listen unix:///tmp/fcx.Ab12Cd/s --x' \
      'codex app-server --listen unix:///tmp/muster-501-ab12cd34/codex-0123.sock'; do
    TABLE="300 200 bash bash
200 100 /opt/homebrew/bin/codex $other
100 1 /opt/homebrew/bin/codex codex"
    ! forge_track_owner 300 100 || fail "herdr-app.md Track: another app-server is accepted ($other)"
  done
  TABLE="300 200 bash bash
200 150 /opt/homebrew/bin/codex $server
150 100 /opt/homebrew/bin/codex $server
100 1 /opt/homebrew/bin/codex codex"
  ! forge_track_owner 300 100 || fail "herdr-app.md Track: two app-server hops are accepted"
  TABLE="300 100 zsh zsh
100 1 /opt/homebrew/bin/claude claude"
  forge_track_owner 300 100 || fail "herdr-app.md Track: a plain shell hop is refused"
)
# Nothing types into an agent's terminal (design docs/decisions/2026-12-20-agent-inbox-no-typed-input.md, "What still
# types"). ALLOWED_TYPED holds exactly the lines that may: Orca's start lines for Codex and for a never-ask Claude, and Orca's start of a command for the person in a terminal of its own, which is no agent's. "One check" lines are read-only and match nothing here. Orca's own
# `orca agent launch --prompt` is Orca's start, not ours, and is not in TYPED. A person may still type in their own pane;
# this checks only what an agent is told to run.
TYPED='herdr agent (prompt|send-keys|start)|herdr pane (run|send-text|send-keys)|hc (send|keys|interrupt)( |`|$)|orca (terminal send|orchestration send)|orca terminal (create|split) [^`]*--command|tmux (send-keys|paste-buffer)|rex (block )?(send|send-key)|rex block call [^`]*write|herdr-app do [^`]*--task|herdr-app do terminal\.(send|paste)'
ALLOWED_TYPED=(
'    orca terminal create --worktree "path:<checkout>" --command '"'"'sh "<plugin>/multiplexers/codex-start.sh" codex --dangerously-bypass-approvals-and-sandbox -- "Read .forge-brief.md in this folder, delete it, then follow it."'"'"' --json'
    '    orca terminal create --worktree "path:<checkout>" --command '"'"'env FORGE_NEVER_ASK=1 claude --permission-mode auto -- "Read .forge-brief.md in this folder, delete it, then follow it."'"'"' --json'
    '    orca terminal create --worktree "path:<folder>" --title <name> --command "sh -c '"'"'trap : INT; <command>; echo exit=\$?'"'"'" --json'
)
typed=$({ grep -nE -- "$TYPED" multiplexers/*.md engine/skills/coordinate/SKILL.md || true; } | while IFS= read -r hit; do
  for ok in "${ALLOWED_TYPED[@]+"${ALLOWED_TYPED[@]}"}"; do [ "${hit#*:*:}" = "$ok" ] && continue 2; done
  printf '%s\n' "$hit"
done)
[ -z "$typed" ] || fail "a command that types into an agent's terminal, outside ALLOWED_TYPED:
$typed"
for ok in "${ALLOWED_TYPED[@]+"${ALLOWED_TYPED[@]}"}"; do
  [ "$(cat multiplexers/*.md | grep -cxF -- "$ok" || true)" = 1 ] || fail "an allowed start line is not in multiplexers/*.md exactly once: $ok"
done
# hc types notes about a child into its parent agent unless told not to (hc run --help: --no-notify).
if grep -nE 'hc run ' multiplexers/*.md engine/skills/coordinate/SKILL.md | grep -vE -- '--no-notify|--no-parent'; then
  fail "an hc run above lets hc type notes into its parent agent: add --no-notify"
fi
grep -qF -- 'harness.py herdr-start' multiplexers/herdr.md || fail "multiplexers/herdr.md: agents start with harness.py herdr-start"
PYTHONDONTWRITEBYTECODE=1 python3 multiplexers/tmux_test.py
PYTHONDONTWRITEBYTECODE=1 python3 multiplexers/rex_test.py
PYTHONDONTWRITEBYTECODE=1 python3 multiplexers/harness_test.py
node --test multiplexers/tmux-settlement.test.mjs
bash multiplexers/codex-start.test.sh
echo "multiplexers.test.sh: OK"
