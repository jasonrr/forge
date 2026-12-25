#!/usr/bin/env bash
# Print the suites for local review (base head) or CI (base head action draft).
# Standards and glossary always run. Missing history must never skip a suite.
set -euo pipefail
full() { echo 'forge home states browser engine'; exit 0; }
base=${1-origin/main} head=${2-HEAD} action=${3-review} draft=${4-false}
case "$action" in push|workflow_dispatch) full;; esac
[[ -n "$base" && -n "$head" ]] || full
changes=$(mktemp); trap 'rm -f "$changes"' EXIT
git diff --no-renames --name-status -z "$base...$head" -- > "$changes" || full
forge=false home=false states=false browser=false engine=false plan=false all=false
while IFS= read -r -d '' status && IFS= read -r -d '' path; do
  if [[ $status == A && $path =~ ^docs/plans/[^/]+\.md$ ]]; then plan=true; fi
  case "$path" in
    docs/muster/setup.md) forge=true ;;
    README.md|docs/surfaces.md) forge=true; home=true ;;
    docs/*.md) ;;
    engine/tests/contract/states/*) engine=true; home=true; states=true ;;
    engine/tests/contract/inbox/*|engine/tests/contract/hooks/*) engine=true; forge=true; home=true ;;
    engine/tests/contract/*) engine=true; home=true ;;
    engine/muster/relay.py|engine/muster/pi_events.ts) engine=true; forge=true ;;
    engine/prompts/standards/*|engine/skills/*|engine/muster/claude_inbox/*) all=true ;;
    engine/*) engine=true ;;
    home/states.test.js) home=true; states=true ;;
    home/*.test.js|home/docs/*.md|home/AGENTS.md) home=true ;;
    home/*)
      home=true; browser=true
      case "$path" in
        home/states.js|home/model.js|home/design.js|home/app/logic.js|home/app/taps.js|home/server.js|home/load.js|home/fake.js) states=true ;;
      esac ;;
    hooks/*|multiplexers/*|skills/*) forge=true; home=true ;;
    pi/*|herdr/*|evals/*|openmausbot/*) forge=true ;;
    *) all=true ;;
  esac
done < "$changes"
# Ready without a plan follows the review push, which already ran these suites.
if [[ $action == ready_for_review ]]; then
  $plan || { echo; exit 0; }
elif $plan && [[ $draft == true ]]; then
  echo; exit 0
fi
$all && full
suites=()
$forge && suites+=(forge)
$home && suites+=(home)
$states && suites+=(states)
$browser && suites+=(browser)
$engine && suites+=(engine)
echo "${suites[*]-}"
