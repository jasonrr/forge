#!/usr/bin/env bash
# Tracking consent is independent of routing; older settings inherit routing.
here="$(cd "$(dirname "$0")" && pwd)"
settings="$(bash "$here/dev-loop.sh")" || exit 1
if grep -qE '^[[:space:]]*tracking[[:space:]]*:' <<<"$settings"; then
  [ "$(grep -cE '^[[:space:]]*tracking[[:space:]]*:' <<<"$settings")" = 1 ] && grep -qx 'tracking: on' <<<"$settings"
else
  grep -qx 'routing: on' <<<"$settings"
fi
