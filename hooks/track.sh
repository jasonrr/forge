#!/usr/bin/env bash
# Reports a session's events to muster for a Full access run. Never fails. Prints nothing and never waits, with four
# exceptions: a relay EnterWorktree finishes before the next tool, a PermissionRequest of an agent whose dialog stays on screen while a hook waits (every agent but Codex) is
# held in the foreground, and prints the decision that Home's tap gave when the tap came before an answer in the terminal.
# With FORGE_NEVER_ASK=1 a Claude PermissionRequest is denied at once and not reported (see below).
# And the Stop of a Claude on a Full access run whose message ends with a question is blocked once and not reported.
# A Claude event carries pid, this script's parent: Claude runs a hook's command through bash, which execs it (seen live,
# 2.1.340), so the parent is the claude process itself. muster reply checks it still runs.
exec 2>/dev/null  # Claude 2.1.340 ignores a held hook's decision while its stderr is an open pipe (seen live)
event="${1:-}"
payload="$(cat)"
# An agent that forge or the relay started at mode auto or yolo never asks for a permission (#880): Claude's auto mode
# opens a dialog that denies itself after 2 minutes, and no key of the payload tells it from one that waits for ever.
# So say no at once and report nothing. A question to the person (AskUserQuestion, a plan) is no permission: it goes on.
# Only in a permission mode that decides by itself: in the others Claude asks for ordinary work, and a no would stop it.
if [ "$event" = PermissionRequest ] && [ "${FORGE_NEVER_ASK:-}" = 1 ]; then
  no="$(jq -c --arg m "Denied by forge: this agent runs at mode auto or yolo, so nobody is asked for a permission. The command did not run. Do not retry it, and do not get the same effect another way. Go on with the rest of the work. If the work cannot go on without it, ask the person with AskUserQuestion. If you do not have that tool, say in your final message what was denied and why you need it." '
    select((.agent // (if has("turn_id") then "codex" else "claude" end)) == "claude")
    | select(.permission_mode as $p | ["auto", "bypassPermissions", "dontAsk"] | index($p))
    | select((.tool_name // "") as $t | $t != "" and $t != "AskUserQuestion" and $t != "ExitPlanMode")
    | {hookSpecificOutput: {hookEventName: "PermissionRequest", decision: {behavior: "deny", message: $m}}}' <<<"$payload")"
  [ -z "$no" ] || { printf '%s\n' "$no"; exit 0; }
fi
[ -z "${MUSTER_PANE:-}" ] || exit 0
command -v muster >/dev/null 2>&1 && command -v jq >/dev/null 2>&1 || exit 0
here="$(cd "$(dirname "$0")" && pwd)"
# A Claude that ends its turn with a question in plain text shows in Home as a stopped agent with no options to pick, and
# the routing block's line about it is not always followed (150 of 1625 turns, December 2026; Codex, pi and omp: 1 of
# 2096). So its Stop is blocked once, and not reported: the turn goes on. stop_hook_active stops a second time.
# Not for `claude -p`: a script reads its last message, and it has no dialog. Its entrypoint variable can be its parent's.
# ponytail: only a message that ends with "?" (closing marks such as ** may follow), and only by the run and the opt-in of
# the payload's own checkout; a question with text after it still ends the turn, and reading more of the text would also
# block answers such as "What now? Nothing."
if [ "$event" = Stop ]; then
  back="$(jq -c --arg r "Your message ends with a question in plain text. The person sees only a stopped agent, with no options to pick. Ask it now with your question tool, AskUserQuestion (it can be a function inside REPL): each open question with its options, the one you recommend first. The person has your message, so do not repeat the rest of it. Only when you do not have that tool, or the message asks the person nothing, end with the same message again." '
    select((.agent // (if has("turn_id") then "codex" else "claude" end)) == "claude")
    | select(.agent_id == null and .stop_hook_active != true)
    | select((.last_assistant_message // "") | test("\\?[\\s*_`\"\u0027)\\]]*$"))
    | {decision: "block", reason: $r}' <<<"$payload")"
  case " $(ps -ww -o command= -p "$PPID") " in *" -p "*|*" --print "*) back="" ;; esac
  if [ -n "$back" ]; then
    dir="$(jq -r '.cwd // empty' <<<"$payload")"
    jq -e '.kind == "full-access"' "$(git -C "${dir:-$PWD}" rev-parse --absolute-git-dir)/muster-card.json" >/dev/null \
      && (cd "${dir:-$PWD}" && bash "$here/tracking.sh") && { printf '%s\n' "$back"; exit 0; }
  fi
fi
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
# A helper's (agent_id) events are reported for one use: its PermissionRequest opens a question (#851: its dialog waits
# for the person, and no event of its parent says so), and its next event, its SubagentStop too, ends that question
# (#864). The engine takes nothing else from them (track.helper_hooked). The PermissionRequest is never held: Claude
# shows that dialog only after the hook returns. A helper's event never makes or repairs a run.
helper="$(jq -r '.agent_id // empty' <<<"$payload")"
[ "$event" = PermissionRequest ] && [ -z "$helper" ] && [ "$(jq -r '.agent' <<<"$payload")" != codex ] && held=1
native_reporter="$(jq -r '.pid // empty' <<<"$payload")"
# A server-started Codex (codex-start.sh, or the engine): hook shell -> `codex app-server … --listen unix://<socket>` -> the Codex screen
# (the pane's own process; probe 2026-12-20). Exactly one such hop is walked, and only when its parent is codex and is
# neither such a server nor the file helper.
codex_server="" codex_socket=""
server_hop() {
  local line up upline
  [ -z "$codex_server" ] || return 1
  line="$(ps -ww -o command= -p "$1")"
  up="$(ps -o comm= -p "$2")"
  [ "${up##*/}" = codex ] || return 1
  upline="$(ps -ww -o command= -p "$2")"
  # The screen's own program and first words only: its first prompt follows "--" on the same line.
  [[ "$upline" =~ ^([^\ ]*/)?codex\ app-server\  ]] && return 1
  [[ "$upline" =~ ^([^\ ]*/)?codex\ --codex-run-as-fs-helper$ ]] && return 1
  case "$line" in *" --listen "*" --listen "*) return 1 ;; esac
  [[ "$line" =~ ^([^\ ]*/)?codex\ app-server\ (-c|--disable|--listen)\  ]] || return 1
  [[ "$line" =~ \ --listen\ unix://(/[^\ ]+)$ ]] || return 1
  codex_socket="${BASH_REMATCH[1]}"
  codex_server="$1"
}
if [ -z "$native_reporter" ]; then
  native_reporter="$PPID"
  for _ in 1 2 3 4; do
    read -r parent command <<<"$(ps -o ppid= -o comm= -p "$native_reporter")"
    case "${command##*/}" in
      sh|bash|zsh|dash|fish) native_reporter="$parent" ;;
      codex) server_hop "$native_reporter" "$parent" && native_reporter="$parent"; break ;;
      *) break ;;
    esac
  done
fi
foreground_reporter() {
  local current="$PPID" wanted="$1" parent command depth
  # Codex hooks may run through a shell wrapper. A nested agent is never a wrapper.
  for depth in 1 2 3 4; do
    [ "$current" = "$wanted" ] && return 0
    read -r parent command <<<"$(ps -o ppid= -o comm= -p "$current")"
    case "${command##*/}" in
      sh|bash|zsh|dash|fish) current="$parent" ;;
      *) if [ -n "$codex_server" ] && [ "$current" = "$codex_server" ]; then current="$parent"; else return 1; fi ;;
    esac
    [ -n "$current" ] && [ "$current" -gt 1 ] || return 1
  done
  [ "$current" = "$wanted" ]
}
reporter_started="$(LC_ALL=C TZ=UTC0 ps -o lstart= -p "$native_reporter" | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')"
reporter_proven=0
foreground_reporter "$native_reporter" && reporter_proven=1
# Codex payloads can omit the process; report it only when the hook's ancestry proves it.
if [ "$reporter_proven" = 1 ]; then
  payload="$(jq -c --argjson p "$native_reporter" 'if .agent == "codex" and (.pid | type) != "number" then .pid = $p else . end' <<<"$payload")"
fi
if [ -n "$codex_server" ]; then  # the client's address (muster/codex_server.py); the thread is the payload's session_id
  codex_started="$(LC_ALL=C TZ=UTC0 ps -o lstart= -p "$codex_server" | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')"
  [ -z "$codex_started" ] || payload="$(jq -c --arg s "$codex_socket" --argjson p "$codex_server" --arg t "$codex_started" \
    '.codex = {socket: $s, pid: $p, started: $t}' <<<"$payload")"
fi
# Finish a session move before the next tool reports against the old track.
entered=""
if [ "$event" = PostToolUse ] && [ -n "${MUSTER_RELAY:-}" ] && [ -z "$helper" ]; then
  entered="$(jq -r 'select(.agent == "claude" and .tool_name == "EnterWorktree") | .tool_response.worktreePath | strings | select(startswith("/"))' <<<"$payload")"
fi
report() {
  local cwd gd common no to ibx pid info proof started reporter mux pane kind rc bound=0 native=0
  if [ -z "${MUSTER_RELAY:-}" ] && [ -n "${TMUX:-}${TMUX_PANE:-}" ]; then
    [ -n "$reporter_started" ] && [ "$reporter_started" = "$(LC_ALL=C TZ=UTC0 ps -o lstart= -p "$native_reporter" | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')" ] || return 0
    kind="$(jq -r '.agent // empty' <<<"$payload")"
    pane="$(muster track --detect --agent "$kind" --reporter "$native_reporter")" || pane=""
    [ "$reporter_started" = "$(LC_ALL=C TZ=UTC0 ps -o lstart= -p "$native_reporter" | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')" ] || return 0
    if [ -n "$pane" ]; then
      payload="$(jq -c --arg pane "$pane" '.address = {multiplexer: "tmux", pane: $pane}' <<<"$payload")"
    elif [ -z "${REX_BLOCK:-}${HC_TERMINAL_ID:-}${ORCA_TERMINAL_HANDLE:-}" ] && [ "${HERDR_ENV:-}" != 1 ]; then
      return 0
    fi
  fi
  # An agent in tmux can inherit REX_BLOCK, and one in Rex can inherit TMUX: only the detect proof says which.
  if [ -z "${MUSTER_RELAY:-}" ] && [ -n "${REX_BLOCK:-}" ] && [ "$(jq -r '.address.multiplexer // empty' <<<"$payload")" != tmux ]; then
    [ -n "$reporter_started" ] && [ "$reporter_started" = "$(LC_ALL=C TZ=UTC0 ps -o lstart= -p "$native_reporter" | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')" ] || return 0
    kind="$(jq -r '.agent // empty' <<<"$payload")"
    pane="$(muster track --detect --multiplexer rex --agent "$kind" --reporter "$native_reporter")" || pane=""
    [ "$reporter_started" = "$(LC_ALL=C TZ=UTC0 ps -o lstart= -p "$native_reporter" | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')" ] || return 0
    if [ -n "$pane" ]; then
      payload="$(jq -c --arg pane "$pane" '.address = {multiplexer: "rex", pane: $pane}' <<<"$payload")"
    elif [ -n "${TMUX:-}${TMUX_PANE:-}" ] && [ -z "${HC_TERMINAL_ID:-}${ORCA_TERMINAL_HANDLE:-}" ] && [ "${HERDR_ENV:-}" != 1 ]; then
      return 0
    fi
  fi
  if ! [[ "$(jq -r '.address.multiplexer // empty' <<<"$payload")" =~ ^(tmux|rex)$ ]] && [ -z "${MUSTER_RELAY:-}" ] && [ -z "${HC_TERMINAL_ID:-}" ] && { [ "${HERDR_ENV:-}" = 1 ] || [ -n "${ORCA_TERMINAL_HANDLE:-}" ]; }; then
    [ "$reporter_proven" = 1 ] || return 0
  fi
  cwd="$(jq -r '.cwd // empty' <<<"$payload")"; [ -n "$cwd" ] || cwd="$PWD"
  if [ -n "${MUSTER_RELAY:-}" ]; then
    cwd="$(muster relay route <<<"$payload")" && [ -n "$cwd" ] || return 0
    [ -z "$entered" ] || cwd="$entered"
    payload="$(jq -c --arg cwd "$cwd" '.cwd = $cwd' <<<"$payload")"
  fi
  if [ "$(jq -r '.address.multiplexer // empty' <<<"$payload")" = herdr-core ]; then
    info="$(perl -e 'alarm 2; exec @ARGV' hc get "$HC_TERMINAL_ID" --json 2>/dev/null)"  # a held PermissionRequest waits here
    pid="$(jq -r '.foreground.pid | select(type == "number" and . > 1 and . == floor)' <<<"$info")"
    reporter="$(jq -r '.pid // empty' <<<"$payload")"
    if [ -n "$pid" ]; then
      if [ -z "$reporter" ]; then
        foreground_reporter "$pid" || return 0
        payload="$(jq -c --argjson pid "$pid" '.pid = $pid' <<<"$payload")"
      elif [ "$pid" != "$reporter" ]; then
        return 0
      fi
    fi
    proof="$(jq -c --argjson pid "${pid:-null}" '
      .labels["forge.track"] as $path
      | (.labels["forge.track-owner"] | fromjson?) as $owner
      | select($pid != null and $owner.pid == $pid and $owner.path == $path and ($path | type == "string" and length > 0))
      | $owner' <<<"$info")"
    to=""
    if [ -n "$proof" ]; then
      started="$(LC_ALL=C TZ=UTC0 ps -o lstart= -p "$pid" | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')"
      to="$(jq -r --arg started "$started" 'select($started != "" and .started == $started) | .path' <<<"$proof")"
    fi
    if [ -n "$to" ]; then
      payload="$(jq -c '.native_track = true' <<<"$payload")"
    else
      to="$(jq -r '.cwd | strings' <<<"$info")"
    fi
    if [ -n "$to" ]; then
      cwd="$to"
      payload="$(jq -c --arg cwd "$cwd" '.cwd = $cwd' <<<"$payload")"
    fi
  fi
  if [ "$(jq -r '.address.multiplexer // empty' <<<"$payload")" != relay ] && [ "$(jq -r '.address.multiplexer // empty' <<<"$payload")" != herdr-core ]; then
    mux="$(jq -r '.address.multiplexer // empty' <<<"$payload")"
    pane="$(jq -r '.address.pane // empty' <<<"$payload")"
    kind="$(jq -r '.agent // empty' <<<"$payload")"
    if [ "$mux" = orca ] || [ "$mux" = herdr ] || [ "$mux" = tmux ] || [ "$mux" = rex ]; then
      native=1
      to="$(muster track --resolve --multiplexer "$mux" --pane "$pane" --agent "$kind" --reporter "$native_reporter")"; rc=$?
      [ "$rc" = 0 ] || [ "$rc" = 1 ] || return 0
      [ "$rc" != 0 ] || [ -n "$to" ] || return 0
      payload="$(jq -c --argjson reporter "$native_reporter" '.native_reporter = $reporter' <<<"$payload")"
      if [ "$rc" = 0 ] && [ -n "$to" ]; then
        bound=1
        cwd="$to"
        payload="$(jq -c --arg cwd "$cwd" --argjson reporter "$native_reporter" '.cwd = $cwd | .native_track = true | .native_reporter = $reporter' <<<"$payload")"
      fi
    fi
  fi
  gd="$(git -C "$cwd" rev-parse --absolute-git-dir 2>/dev/null)" || return 0
  common="$(git -C "$cwd" rev-parse --path-format=absolute --git-common-dir 2>/dev/null)" || return 0
  [ "$gd" != "$common" ] || return 0
  (cd "$cwd" && bash "$here/tracking.sh" 2>/dev/null) || return 0
  if [ -n "$entered" ]; then
    muster relay track "$MUSTER_RELAY" --cwd "$entered" || return 0
  fi
  if [ -n "$helper" ] && [ "$bound" != 1 ] && [ "$native" != 1 ]; then
    [ -f "$gd/muster-card.json" ] || return 0  # a helper in a worktree of its own: its event never makes a run
  elif [ ! -f "$gd/muster-card.json" ] && [ "$bound" != 1 ] && [ "$native" != 1 ]; then
    no="${TMPDIR:-/tmp}/forge-no-card-$(printf %s "$gd" | cksum | cut -d' ' -f1)"  # failed card creation backoff outside the repository
    [ -z "$(find "$no" -mmin -10 2>/dev/null)" ] || return 0
    muster track --cwd "$cwd" >/dev/null 2>&1
    [ -f "$gd/muster-card.json" ] || { : > "$no"; return 0; }
  fi
  jq -e 'type == "object" and has("card") and .kind != "full-access"' "$gd/muster-card.json" >/dev/null 2>&1 && return 0
  [ -n "$helper" ] || payload="$(jq -c '.recover_link = true' <<<"$payload")"
  if [ "$(jq -r '.agent' <<<"$payload")" = claude ] && [ -n "${CLAUDE_PLUGIN_DATA:-}" ] && [[ "${CLAUDE_PID:-}" =~ ^[0-9]+$ ]]; then
    ibx="$CLAUDE_PLUGIN_DATA/inbox/$CLAUDE_PID"  # the forge reader (hooks/inbox.js) opens when `in` exists
    mkdir -p -m 700 "$ibx/in" "$ibx/out" && chmod 700 "$CLAUDE_PLUGIN_DATA/inbox" "$ibx" 2>/dev/null
    if [ -f "$ibx/out/ready.json" ] && ibx="$(cd "$ibx" && pwd -P)"; then
      payload="$(jq -c --arg i "$ibx/in" --arg o "$ibx/out" '.inbox = $i | .outbox = $o' <<<"$payload")"
    fi
  fi
  case "$event" in
    UserPromptSubmit|SubagentActivity) to=prompt ;;
    SubagentStop) [ -n "$helper" ] && to=prompt || return 0 ;;  # only as the end of that helper's question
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
if [ "$held" = 1 ]; then report 2>/dev/null
elif [ -n "$entered" ]; then report >/dev/null 2>&1
else report >/dev/null 2>&1 </dev/null & fi
exit 0
