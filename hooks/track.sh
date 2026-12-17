#!/usr/bin/env bash
# Reports a session's events to muster for a Full access run. Never fails. Prints nothing and never waits, with one
# exception: a PermissionRequest of an agent whose dialog stays on screen while a hook waits (every agent but Codex) is
# held in the foreground, and prints the decision that Home's tap gave when the tap came before an answer in the terminal.
# A Claude event carries pid, this script's parent: Claude runs a hook's command through bash, which execs it (seen live,
# 2.1.340), so the parent is the claude process itself. muster reply checks it still runs.
exec 2>/dev/null  # Claude 2.1.340 ignores a held hook's decision while its stderr is an open pipe (seen live)
event="${1:-}"
[ -z "${MUSTER_PANE:-}" ] || exit 0
command -v muster >/dev/null 2>&1 && command -v jq >/dev/null 2>&1 || exit 0
payload="$(cat)"
here="$(cd "$(dirname "$0")" && pwd)"
payload="$(jq -c --arg ppid "$PPID" --arg hc "${HC_TERMINAL_ID:-}" --arg he "${HERDR_ENV:-}" --arg hp "${HERDR_PANE_ID:-}" --arg orca "${ORCA_TERMINAL_HANDLE:-}" --arg relay "${MUSTER_RELAY:-}" '
  .at = (.at // now)
  | .agent = (.agent // (if has("turn_id") then "codex" else "claude" end))
  | if .agent == "claude" and (.pid | type) != "number" then .pid = ($ppid | tonumber) else . end
  | if $relay != "" then .address = {multiplexer: "relay", pane: $relay}
    elif $hc != "" then .address = {multiplexer: "herdr-core", pane: $hc}
    elif $he == "1" and $hp != "" then .address = {multiplexer: "herdr", pane: $hp}
    elif $orca != "" then .address = {multiplexer: "orca", pane: $orca} else . end' <<<"$payload" 2>/dev/null)" || exit 0
[ -n "$payload" ] || exit 0
held=0  # Codex hides its own prompt while a hook waits, so its hook only reports
[ "$event" = PermissionRequest ] && [ "$(jq -r '.agent' <<<"$payload")" != codex ] && held=1
report() {
  local cwd gd common no to pid
  cwd="$(jq -r '.cwd // empty' <<<"$payload")"; [ -n "$cwd" ] || cwd="$PWD"
  gd="$(git -C "$cwd" rev-parse --absolute-git-dir 2>/dev/null)" || return 0
  common="$(git -C "$cwd" rev-parse --path-format=absolute --git-common-dir 2>/dev/null)" || return 0
  if [ "$gd" = "$common" ] && [ -n "${HC_TERMINAL_ID:-}" ] && [ -z "${MUSTER_RELAY:-}" ] && [ "$(jq -r '.agent' <<<"$payload")" != claude ]; then
    # A session that moved into a worktree with cd (pi, omp, Codex) keeps its first folder; its terminal's forge.track label names
    # the worktree (multiplexers/herdr-app.md, Track). It counts only for a linked worktree of this repository. Not for Claude:
    # its events carry the folder it is in, so one from the main checkout is in the main checkout, whatever an old label says.
    no="${TMPDIR:-/tmp}/forge-no-track-$(printf %s "$gd" | cksum | cut -d' ' -f1)"  # no opt-in, no call to the multiplexer
    [ -z "$(find "$no" -mmin -10 2>/dev/null)" ] || return 0
    (cd "$cwd" && bash "$here/dev-loop.sh" 2>/dev/null) | grep -q '^routing: on$' || { : > "$no"; return 0; }
    # ponytail: one dev-loop.sh run and one hc call for each event in a main checkout; cache by terminal if that is ever slow
    to="$(perl -e 'alarm 2; exec @ARGV' hc get "$HC_TERMINAL_ID" --json 2>/dev/null | jq -r '.labels["forge.track"] // empty' 2>/dev/null)"  # 2 s: a held PermissionRequest waits here
    [ -n "$to" ] && [ "$(git -C "$to" rev-parse --path-format=absolute --git-common-dir 2>/dev/null)" = "$common" ] || return 0
    cwd="$to"; gd="$(git -C "$cwd" rev-parse --absolute-git-dir 2>/dev/null)" || return 0
    payload="$(jq -c --arg cwd "$cwd" '.cwd = $cwd' <<<"$payload")"
  fi
  [ "$gd" != "$common" ] || return 0
  no="${TMPDIR:-/tmp}/forge-no-track-$(printf %s "$gd" | cksum | cut -d' ' -f1)"  # outside the repository: no opt-in, no write there
  if [ ! -f "$gd/muster-card.json" ]; then
    [ -z "$(find "$no" -mmin -10 2>/dev/null)" ] || return 0
    (cd "$cwd" && bash "$here/dev-loop.sh" 2>/dev/null) | grep -q '^routing: on$' || { : > "$no"; return 0; }
    muster track --cwd "$cwd" >/dev/null 2>&1
    [ -f "$gd/muster-card.json" ] || { : > "$no"; return 0; }
  fi
  jq -e '.kind == "full-access"' "$gd/muster-card.json" >/dev/null 2>&1 || return 0
  # An existing link keeps reporting activity when routing changes. Skill observation still needs opt-in.
  if { [ "$event" = SubagentActivity ] && jq -e 'has("skill_entry")' <<<"$payload" >/dev/null; } ||
     { [ "$event" = UserPromptSubmit ] && jq -e '(.prompt // "") | strings | test("^[/\u0024][[:alnum:]_-]+:")' <<<"$payload" >/dev/null; } ||
     { [ "$event" = PostToolUse ] && jq -e '.agent == "claude" and .tool_name == "Skill"' <<<"$payload" >/dev/null; }; then
    if ! (cd "$cwd" && bash "$here/dev-loop.sh" 2>/dev/null) | grep -q '^routing: on$'; then
      if [ "$event" = SubagentActivity ]; then
        jq -e '.agent == "omp" and (.prompt | type == "string")' <<<"$payload" >/dev/null || return 0
        payload="$(jq -c 'del(.skill_entry) | .hook_event_name = "UserPromptSubmit"' <<<"$payload")"
      else
        payload="$(jq -c '.phase_disabled = true' <<<"$payload")"
      fi
    fi
  fi
  case "$event" in
    UserPromptSubmit|SubagentActivity) to=prompt ;;
    PostToolUse|PostToolUseFailure) case "$(jq -r '.tool_name // empty' <<<"$payload")" in request_user_input*) to=ask ;; *) to=prompt ;; esac ;;
    PermissionRequest) [ "$held" = 1 ] && to=permission || to=ask ;;
    Ask) to=ask ;;
    Stop) to=stop ;;
    SessionEnd) to=session-end ;;
    *) return 0 ;;
  esac
  if [ "$to" = permission ]; then  # stdout is muster's alone: the decision, or nothing
    muster hook permission <<<"$payload" 2>/dev/null &
    pid=$!
    trap 'kill -TERM "$pid" 2>/dev/null' TERM INT  # answered in the terminal (Claude: a denial; pi, omp: any answer): muster ends its request
    ( while kill -0 "$PPID" 2>/dev/null && kill -0 "$pid" 2>/dev/null; do sleep 2; done
      kill -TERM "$pid" 2>/dev/null ) >/dev/null 2>&1 </dev/null &  # the agent died without a signal: end the request too
    wait "$pid"; wait "$pid" 2>/dev/null  # the first wait returns when the trap runs; the second waits for muster to end
    return 0
  fi
  muster hook "$to" <<<"$payload" >/dev/null 2>&1
}
if [ "$held" = 1 ]; then report 2>/dev/null; else report >/dev/null 2>&1 </dev/null & fi
exit 0
