#!/usr/bin/env bash
# Fails when a word that GLOSSARY.md retired is back: in a tracked or new file, or in a file's name.
# RETIRED holds one extended regular expression for each retired word, matched in any letter case. Each
# rename in docs/decisions/2026-12-04-glossary-renames.md adds its word here. The records of the past are
# skipped, and so are the _Avoid_ lines of GLOSSARY.md, which must name the retired words.
# SCOPED holds a word that is retired only under some paths (the build checklist keeps the bare word elsewhere).
# card, backend and board are retired only where they meant the board of cards; a word in backticks or quotes passes.
# Usage: bash hooks/glossary.test.sh [path ...]   (no path: the whole repository). Run from anywhere.
# Exit 1: a retired word is back. Exit 2: a path does not exist or git grep failed.
set -euo pipefail
cd "$(dirname "$0")/.."
RETIRED=('(^|[^s.])park' '(^|[^l])\.park' 'ispark' 'shel[fv]' '--decide' 'decide: ?(ask|auto|yolo|always|<)' '`decide:?`' 'decide(Of|=)' 'this\.decide' $'["\']decide["\']'
  'level(Of|Now|Line|Pick|_Q)' 'orchestrator\.level' '(^|[^a-z_.-])levels?([^a-z_]|$)'
  '(^|[^a-z.])tiers?([^a-z:]|$)' '\.tier(s|_|\()' 'orchestrator\.tier' 'model[ _-]word'
  'hand[ _-]offs?' 'handed[ _-]off' 'hands off' 'handing off' 'hand(s|ed|ing)? it off' 'handed\.json' 'canhandoff|handoffargv'
  'build-with:? *`?(together|handed)' '--build-with +together' $'["\'`]together["\'`]'
  'builder[-_ ]models?' 'chosen-builder' 'builder settings' '(^|[^a-z])implementers?([^a-z]|$)' 'build controllers?|the controller (lands|only)|are the controller'
  'muster\.hosts|from \.hosts|import hosts' 'host_(block|refusal)' 'role_hosts' $'["\']host["\']' 'terminal hosts?' '(herdr|orca|herdr-core) host'
  'host[:=] *"?(herdr|orca)' 'host = "'
  'muster[./ ]ledger' 'ledger\.py' 'ledger (card|id|comment)s?' $'["\']ledger["\']'
  'release[ _-]?cards?([^a-z]|$)'
  'kanban' 'files[ _-]backend' '(run|review|wait|notice|issue|activate|warning|cue) cards?([^a-z]|$)'
  '(on|from|of) (the|muster.s) board|board of cards|the board.s|cards/<board>')
SKIP=(':!docs/decisions' ':!docs/learnings.md' ':!docs/learnings/' ':!docs/plans' ':!engine/docs/plans' ':!GLOSSARY.md' ':!hooks/glossary.test.sh' ':!scripts/renames' ':!home/vendor' ':!engine/muster/gitleaks.toml' ':!evals/*/design.md' ':!evals/*/bug.diff')
[ $# -gt 0 ] || set -- .
for p in "$@"; do [ -e "$p" ] || { echo "glossary.test.sh: no such path: $p" >&2; exit 2; }; done
bad=0
for re in "${RETIRED[@]}"; do
  rc=0; git grep -n -I -i -E --untracked -e "$re" -- "$@" "${SKIP[@]}" || rc=$?
  [ "$rc" -le 1 ] || { echo "glossary.test.sh: git grep failed (exit $rc) for: $re" >&2; exit 2; }
  [ "$rc" != 0 ] || bad=1
  if git ls-files --cached --others --exclude-standard -- "$@" "${SKIP[@]}" | grep -i -E -- "$re"; then bad=1; fi
  if grep -n -i -E -- "$re" GLOSSARY.md | grep -v ':_Avoid_: '; then bad=1; fi
done
# Words that are retired only under some paths: "<paths, separated by spaces>::<expression>".
SCOPED=('engine docs/muster docs/surfaces.md docs/review-lenses.md herdr openmausbot scripts hooks pi multiplexers skills/coordinate skills/AGENTS.md AGENTS.md::ledger'
  'docs/muster skills/coordinate engine/skills engine/prompts engine/README.md engine/AGENTS.md AGENTS.md hooks/AGENTS.md multiplexers/AGENTS.md skills/AGENTS.md scripts/AGENTS.md::^([^`]*`[^`]*`)*[^`]*(^|[^a-z_$"/.`-])cards?([^a-z_"/. -]|$| ([^f]|f[^i]|fi[^l]|fil[^e]))'
  'docs/muster skills/coordinate engine/skills engine/prompts engine/README.md engine/AGENTS.md AGENTS.md hooks/AGENTS.md multiplexers/AGENTS.md skills/AGENTS.md scripts/AGENTS.md::^([^`]*`[^`]*`)*[^`]*(^|[^a-z_$"/.`-])backends?([^a-z_"/.-]|$)'
  'engine docs/muster docs/surfaces.md skills/coordinate AGENTS.md hooks/AGENTS.md multiplexers/AGENTS.md skills/AGENTS.md scripts/AGENTS.md README.md::(^|[^a-z_"])boards?([^a-z_"]|$)')
for entry in "${SCOPED[@]}"; do
  read -r -a paths <<< "${entry%%::*}"; re="${entry#*::}"
  rc=0; git grep -n -I -i -E --untracked -e "$re" -- "${paths[@]}" "${SKIP[@]}" || rc=$?
  [ "$rc" -le 1 ] || { echo "glossary.test.sh: git grep failed (exit $rc) for: $re" >&2; exit 2; }
  [ "$rc" != 0 ] || bad=1
done
if [ "$bad" != 0 ]; then
  echo "glossary.test.sh: a retired word is back (the lines above). GLOSSARY.md names the word to use." >&2
  exit 1
fi
echo "glossary.test.sh: OK"
