#!/usr/bin/env bash
# Reports a session's events to muster for a Full access run. Prints nothing, never fails, never waits.
event="${1:-}"
[ -z "${MUSTER_PANE:-}" ] || exit 0
command -v muster >/dev/null 2>&1 && command -v jq >/dev/null 2>&1 || exit 0
payload="$(cat)"
here="$(cd "$(dirname "$0")" && pwd)"
payload="$(jq -c --arg hc "${HC_TERMINAL_ID:-}" --arg he "${HERDR_ENV:-}" --arg hp "${HERDR_PANE_ID:-}" --arg orca "${ORCA_TERMINAL_HANDLE:-}" '
  .at = (.at // now)
  | .agent = (.agent // (if has("turn_id") then "codex" else "claude" end))
  | if $hc != "" then .address = {multiplexer: "herdr-core", pane: $hc}
    elif $he == "1" and $hp != "" then .address = {multiplexer: "herdr", pane: $hp}
    elif $orca != "" then .address = {multiplexer: "orca", pane: $orca} else . end' <<<"$payload" 2>/dev/null)" || exit 0
[ -n "$payload" ] || exit 0
(
  cwd="$(jq -r '.cwd // empty' <<<"$payload")"; [ -n "$cwd" ] || cwd="$PWD"
  gd="$(git -C "$cwd" rev-parse --absolute-git-dir 2>/dev/null)" || exit 0
  common="$(git -C "$cwd" rev-parse --path-format=absolute --git-common-dir 2>/dev/null)" || exit 0
  [ "$gd" != "$common" ] || exit 0
  no="${TMPDIR:-/tmp}/forge-no-track-$(printf %s "$gd" | cksum | cut -d' ' -f1)"  # outside the repository: no opt-in, no write there
  if [ ! -f "$gd/muster-card.json" ]; then
    [ -z "$(find "$no" -mmin -10 2>/dev/null)" ] || exit 0
    (cd "$cwd" && bash "$here/dev-loop.sh" 2>/dev/null) | grep -q '^routing: on$' || { : > "$no"; exit 0; }
    muster track --cwd "$cwd"
    [ -f "$gd/muster-card.json" ] || { : > "$no"; exit 0; }
  fi
  jq -e '.kind == "full-access"' "$gd/muster-card.json" >/dev/null 2>&1 || exit 0
  case "$event" in
    UserPromptSubmit) to=prompt ;;
    PostToolUse) case "$(jq -r '.tool_name // empty' <<<"$payload")" in request_user_input*) to=ask ;; *) to=prompt ;; esac ;;
    PermissionRequest|Ask) to=ask ;;
    Stop) to=stop ;;
    SessionEnd) to=session-end ;;
    *) exit 0 ;;
  esac
  muster hook "$to" <<<"$payload"
) >/dev/null 2>&1 </dev/null &
exit 0
