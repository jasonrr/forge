#!/usr/bin/env bash
# Tracking consent is independent of routing; older settings inherit routing.
set -o pipefail
here="$(cd "$(dirname "$0")" && pwd)"
bash "$here/dev-loop.sh" | awk '
  /^[[:space:]]*tracking[[:space:]]*:/ || /^[[:space:]]*tracking[[:space:]]*=/ || /^[[:space:]]*tracking[[:space:]]+(on|off)[[:space:]]*$/ { count++; if ($0 == "tracking: on") enabled = 1 }
  $0 == "routing: on" { routing = 1 }
  END { exit !(count ? count == 1 && enabled : routing) }
'
