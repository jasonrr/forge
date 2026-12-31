#!/usr/bin/env bash
# Runs track.sh against a scratch repo with a fake muster: what it calls, when, and that it never prints or fails.
set -uo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
unset TMUX TMUX_PANE REX_BLOCK HC_TERMINAL_ID HERDR_ENV HERDR_PANE_ID ORCA_TERMINAL_HANDLE MUSTER_PANE MUSTER_RELAY FORGE_NEVER_ASK
t="$(mktemp -d "${TMPDIR:-/tmp}/forge.XXXXXX")"; export GIT_CEILING_DIRECTORIES="$t" TMPDIR="$t"; trap 'rm -rf "$t"' EXIT
g="git -c user.name=t -c user.email=t@t -c commit.gpgsign=false"
main="$t/main"; mkdir -p "$main/.claude" "$t/bin"; git -C "$main" init -q -b main
printf 'routing: on\n' > "$main/.claude/dev-loop.md"; git -C "$main" add -f .claude; $g -C "$main" commit -qm a
wt() { git -C "$main" worktree add -q -b "$1" "$t/$1"; }
log="$t/log"
cat > "$t/bin/muster" <<'EOF'
#!/usr/bin/env bash
{ [ "$1 $2" = "relay route" ] || [ "$1 $2" = "track --resolve" ] || [ "$1 $2" = "track --detect" ] || printf '%s\n' "$*"; if [ "$1" = hook ]; then cat; echo; fi; } >> "$MLOG"
if [ "$1 $2" = "track --detect" ]; then
  if [ -n "${DETECT_BLOCK:-}" ]; then
    touch "$DETECT_BLOCK.started"
    while [ ! -e "$DETECT_BLOCK.release" ]; do sleep 0.05; done
  fi
  echo "$*" >> "$MLOG.detect"
  found="${TMUX_DETECTED:-}"
  [ "$3 $4" != "--multiplexer rex" ] || found="${REX_DETECTED:-}"
  [ -n "$found" ] || exit 1
  printf "%s\n" "$found"
  exit 0
fi
if [ "$1 $2" = "relay track" ] && [ -n "${BUSY:-}" ]; then exit 1; fi
if [ "$1 $2" = "relay route" ]; then
  cat >/dev/null
  [ -n "${RELAY_TRACK:-}" ] || exit 1
  printf '%s\n' "$RELAY_TRACK"
fi
if [ "$1" = track ]; then
  if [ "$2" = --resolve ]; then
    [ -z "${INVALID_TRACK:-}" ] || exit 2
    [ -z "${EMPTY_TRACK:-}" ] || exit 0
    [ -n "${BOUND_TRACK:-}" ] || exit 1
    printf '%s\n' "$BOUND_TRACK"
    exit 0
  fi
  echo t_1
  if [ -z "${NOLINK:-}" ]; then
    [ "$2" = --cwd ] && echo '{"card":"t_1","kind":"full-access"}' > "$(git -C "$3" rev-parse --absolute-git-dir)/muster-card.json"
  fi
fi
if [ "$1 $2" = "hook permission" ]; then
  [ -z "${EXIT2:-}" ] || exit 2
  if [ -n "${SLEEPY:-}" ]; then trap 'echo x > "$MARK"; exit 0' TERM; sleep 30 & wait $!; exit 0; fi
  echo '{"hookSpecificOutput":{"hookEventName":"PermissionRequest","decision":{"behavior":"allow"}}}'
fi
exit 0
EOF
chmod +x "$t/bin/muster"; export MLOG="$log" PATH="$t/bin:$PATH"
fail=0; bad() { echo "FAIL: $*"; fail=1; }
# Tracking is independent of routing; absent tracking retains the legacy setting.
mkdir -p "$t/settings/.claude"
check_tracking() {
  printf '%s\n' "$1" > "$t/settings/.claude/dev-loop.md"
  (cd "$t/settings" && bash "$here/tracking.sh") >/dev/null 2>&1; rc=$?
  [ "$rc" = "$2" ] || bad "tracking setting $1 returned $rc, expected $2"
}
check_tracking $'routing: on\ntracking: on' 0
check_tracking $'routing: off\ntracking: on' 0
check_tracking $'routing: on\ntracking: off' 1
check_tracking $'routing: off\ntracking: off' 1
check_tracking 'routing: on' 0
check_tracking 'routing: off' 1
check_tracking $'routing: on\ntracking: maybe' 1
check_tracking $'routing: on\ntracking off' 1
check_tracking $'routing: on\ntracking off # disabled' 1
check_tracking $'routing: on\ntracking on' 1
check_tracking $'routing: on\ntracking=off' 1
check_tracking $'routing: on\ntracking = on' 1
check_tracking $'routing: on\ntracking progress' 0
check_tracking $'routing: on\ntracking: on\ntracking: off' 1
rm "$t/settings/.claude/dev-loop.md"
(cd "$t/settings" && bash "$here/tracking.sh") >/dev/null 2>&1 && bad "missing settings enabled tracking"

# fire EVENT PAYLOAD: runs the script, checks silence and exit 0, then waits up to 5 s for a log
fire() { : > "$log"; local out rc; out="$(printf '%s' "$2" | bash "$here/track.sh" "$1" 2>&1)"; rc=$?
  [ $rc -eq 0 ] || bad "exit $rc for $1"; [ -z "$out" ] || bad "output for $1: $out"
  for _ in $(seq 50); do [ -s "$log" ] && break; sleep 0.1; done; sleep 0.2; }
# held EVENT PAYLOAD: runs the script in the foreground, keeps stdout in $held_out, checks exit 0
held() { : > "$log"; local rc; held_out="$(printf '%s' "$2" | bash "$here/track.sh" "$1" 2>/dev/null)"; rc=$?
  [ $rc -eq 0 ] || bad "exit $rc for $1"; }
none() { : > "$log"; local out rc; out="$(printf '%s' "$2" | bash "$here/track.sh" "$1" 2>&1)"; rc=$?
  [ $rc -eq 0 ] || bad "exit $rc ($3)"; [ -z "$out" ] || bad "output ($3): $out"; sleep 1; [ ! -s "$log" ] || bad "muster called ($3): $(cat "$log")"; }
# An ordinary hook returns while native detection is blocked.
DETECT_BLOCK="$t/detector" TMUX="/tmp/fake,1,0" TMUX_PANE="%0" bash "$here/track.sh" Stop <<EOF &
{"cwd":"$main","agent":"pi","pid":$$}
EOF
hook_pid=$!
for _ in $(seq 100); do [ -e "$t/detector.started" ] && break; sleep 0.05; done
[ -e "$t/detector.started" ] || bad "detector did not start"
if kill -0 "$hook_pid" 2>/dev/null; then bad "blocked detector held ordinary hook"; fi
touch "$t/detector.release"
wait "$hook_pid" || bad "blocked detector hook failed"
wt feat-bound
BOUND_TRACK="$t/feat-bound" ORCA_TERMINAL_HANDLE=h fire Stop "{\"cwd\":\"$main\",\"agent\":\"pi\",\"pid\":$$}"
grep -q '^hook stop$' "$log" || bad "native binding did not route main checkout event"
! grep -q '^track --cwd' "$log" || bad "bound hook attempted legacy track write"
grep -q '"native_track":true' "$log" || bad "native binding proof missing"
EMPTY_TRACK=1 ORCA_TERMINAL_HANDLE=h none Stop "{\"cwd\":\"$t/feat-bound\",\"agent\":\"pi\",\"pid\":$$}" "empty native resolution"
BOUND_TRACK="$t/feat-bound" HERDR_ENV=1 HERDR_PANE_ID=p1 held PermissionRequest "{\"cwd\":\"$main\",\"agent\":\"pi\",\"pid\":$$}"
[ "$held_out" = '{"hookSpecificOutput":{"hookEventName":"PermissionRequest","decision":{"behavior":"allow"}}}' ] || bad "bound Herdr permission lost answer"
grep -q '"native_reporter":' "$log" || bad "bound Herdr reporter missing"
BOUND_TRACK="$t/feat-bound" ORCA_TERMINAL_HANDLE=h fire Stop "{\"cwd\":\"$main\",\"agent\":\"pi\",\"pid\":$$,\"at\":123}"
grep -q '"at":123' "$log" || bad "bound event timestamp changed"
wt feat-helper
none PermissionRequest "{\"cwd\":\"$t/feat-helper\",\"agent\":\"claude\",\"agent_id\":\"child\"}" "a helper in a worktree of its own makes no run"
# #851: a helper's PermissionRequest is reported. It is never held: its dialog shows only after the hook returns.
# #864: its other events are reported too, and its SubagentStop: the engine ends that helper's question with them.
BOUND_TRACK="$t/feat-bound" ORCA_TERMINAL_HANDLE=h fire PostToolUse "{\"cwd\":\"$main\",\"agent\":\"claude\",\"pid\":$$,\"agent_id\":\"child\"}"
grep -q '^hook prompt$' "$log" && grep -q '"agent_id":"child"' "$log" || bad "native child's tool event not reported: $(cat "$log")"
BOUND_TRACK="$t/feat-bound" ORCA_TERMINAL_HANDLE=h fire SubagentStop "{\"cwd\":\"$main\",\"agent\":\"claude\",\"pid\":$$,\"agent_id\":\"child\"}"
grep -q '^hook prompt$' "$log" && grep -q '"agent_id":"child"' "$log" || bad "native child's end not reported: $(cat "$log")"
BOUND_TRACK="$t/feat-bound" ORCA_TERMINAL_HANDLE=h none SubagentStop "{\"cwd\":\"$main\",\"agent\":\"claude\",\"pid\":$$}" "a SubagentStop that names no helper"
none PostToolUse "{\"cwd\":\"$t/feat-helper\",\"agent\":\"claude\",\"agent_id\":\"child\"}" "a helper's tool event in a worktree of its own makes no run"
BOUND_TRACK="$t/feat-bound" ORCA_TERMINAL_HANDLE=h fire PermissionRequest "{\"cwd\":\"$main\",\"agent\":\"pi\",\"pid\":$$,\"agent_id\":\"child\"}"
grep -q '^hook ask$' "$log" && grep -q '"agent_id":"child"' "$log" || bad "native child's permission request not reported: $(cat "$log")"
ORCA_TERMINAL_HANDLE=h fire Stop "{\"cwd\":\"$t/feat-bound\",\"agent\":\"pi\",\"pid\":$$}"
grep -q '"native_reporter":' "$log" || bad "unbound native reporter missing"
! grep -q '"native_track":true' "$log" || bad "unbound native claimed binding"
INVALID_TRACK=1 ORCA_TERMINAL_HANDLE=h none Stop "{\"cwd\":\"$t/feat-bound\",\"agent\":\"pi\",\"pid\":$$}" "invalid native owner"
wt feat-a; w="$t/feat-a"
fire UserPromptSubmit "{\"cwd\":\"$w\",\"session_id\":\"s1\"}"
[ "$(sed -n 1p "$log")" = "track --cwd $w" ] || bad "track call: $(cat "$log")"
[ "$(sed -n 2p "$log")" = "hook prompt" ] || bad "hook prompt: $(cat "$log")"
sed -n 3p "$log" | jq -e '(.at|type=="number") and .session_id=="s1" and .cwd=="'"$w"'" and .agent=="claude" and (has("address")|not)' >/dev/null || bad "payload: $(sed -n 3p "$log")"
fire Stop "{\"cwd\":\"$w\",\"session_id\":\"s1\"}"
grep -q '^track' "$log" && bad "second track call"; [ "$(sed -n 1p "$log")" = "hook stop" ] || bad "stop: $(cat "$log")"
fire SessionEnd "{\"cwd\":\"$w\"}"; [ "$(sed -n 1p "$log")" = "hook session-end" ] || bad "session-end"
dec='{"hookSpecificOutput":{"hookEventName":"PermissionRequest","decision":{"behavior":"allow"}}}'
held PermissionRequest "{\"cwd\":\"$w\",\"tool_name\":\"Bash\",\"x\":1}"
[ "$held_out" = "$dec" ] || bad "claude permission stdout: $held_out"
[ "$(sed -n 1p "$log")" = "hook permission" ] || bad "claude permission: $(cat "$log")"
sed -n 2p "$log" | jq -e '.x==1 and .tool_name=="Bash" and .agent=="claude"' >/dev/null || bad "permission payload"
fire PermissionRequest "{\"cwd\":\"$w\",\"turn_id\":\"x\",\"x\":1}"
[ "$(sed -n 1p "$log")" = "hook ask" ] || bad "codex permission: $(cat "$log")"
held PermissionRequest "{\"cwd\":\"$w\",\"agent\":\"pi\"}"
[ "$held_out" = "$dec" ] && [ "$(sed -n 1p "$log")" = "hook permission" ] || bad "pi permission: $held_out $(cat "$log")"
EXIT2=1 held PermissionRequest "{\"cwd\":\"$w\"}"; [ -z "$held_out" ] || bad "exit 2 printed: $held_out"
# #880: an agent that never asks is told no at once, and nothing is reported
auto="$(jq -c --arg w "$w" '.request | .cwd = $w' "$here/../engine/tests/contract/hooks/permission-auto.json")"
denied() { jq -e '.hookSpecificOutput | .hookEventName=="PermissionRequest" and .decision.behavior=="deny" and (.decision.message | length > 0)' <<<"$held_out" >/dev/null || bad "no denial ($1): $held_out"
  sleep 1; [ ! -s "$log" ] || bad "a denial was reported ($1): $(cat "$log")"; }
asked() { [ "$held_out" = "$dec" ] && [ "$(sed -n 1p "$log")" = "hook permission" ] || bad "not asked ($1): $held_out $(cat "$log")"; }
never() { FORGE_NEVER_ASK=1 held PermissionRequest "$(jq -c "$1" <<<"$auto")"; }
never .; denied auto
MUSTER_PANE=1 never .; denied "MUSTER_PANE set"
never '.agent_id = "child"'; denied "a helper"
never ".cwd = \"$main\""; denied "no linked worktree"
never '.permission_mode = "bypassPermissions"'; denied bypassPermissions
never '.permission_mode = "dontAsk"'; denied dontAsk
for mode in default acceptEdits plan; do never ".permission_mode = \"$mode\""; asked "$mode"; done
never 'del(.permission_mode)'; asked "no permission mode"
for tool in AskUserQuestion ExitPlanMode; do never ".tool_name = \"$tool\""; asked "$tool"; done
never '.agent = "pi"'; asked pi
FORGE_NEVER_ASK=1 fire PermissionRequest "$(jq -c '.turn_id = "x"' <<<"$auto")"
[ "$(sed -n 1p "$log")" = "hook ask" ] || bad "a Codex request: $(cat "$log")"
FORGE_NEVER_ASK=0 held PermissionRequest "$auto"; asked "FORGE_NEVER_ASK=0"
none PermissionRequest "{\"cwd\":\"$main\"}" "permission in the main checkout"
MUSTER_PANE=1 none PermissionRequest "{\"cwd\":\"$w\"}" "permission with MUSTER_PANE"
# no link yet: muster track runs first and its card id stays out of stdout
wt feat-h; held PermissionRequest "{\"cwd\":\"$t/feat-h\"}"
[ "$held_out" = "$dec" ] || bad "no link yet, stdout: $held_out"
[ "$(sed -n 1p "$log")" = "track --cwd $t/feat-h" ] && [ "$(sed -n 2p "$log")" = "hook permission" ] || bad "no link yet: $(cat "$log")"
# SIGTERM reaches muster
export MARK="$t/mark"; rm -f "$MARK"; : > "$log"
SLEEPY=1 bash "$here/track.sh" PermissionRequest <<<"{\"cwd\":\"$w\"}" >/dev/null 2>&1 & hp=$!
for _ in $(seq 50); do grep -q '^hook permission' "$log" && break; sleep 0.1; done; sleep 0.5
kill -TERM "$hp"; for _ in $(seq 50); do [ -e "$MARK" ] && break; sleep 0.1; done
[ -e "$MARK" ] || bad "SIGTERM did not reach muster"
wait "$hp" 2>/dev/null
# the agent dies: the hook ends muster
rm -f "$MARK"; : > "$log"
{ SLEEPY=1 bash -c 'bash "$1/track.sh" PermissionRequest <<<"$2" >/dev/null 2>&1 & sleep 1; kill -9 $$' _ "$here" "{\"cwd\":\"$w\"}"; } 2>/dev/null
for _ in $(seq 100); do [ -e "$MARK" ] && break; sleep 0.1; done
[ -e "$MARK" ] || bad "muster not ended after its agent died"
# A Claude on a Full access run that ends its turn with a question in plain text goes on once, to ask it in its dialog,
# and that Stop is not reported. Any other Stop is reported and prints nothing.
stop="$(jq -c --arg w "$w" '.shell | .cwd = $w | .background_tasks = [] | .last_assistant_message = "**Questions**\n1. Count the list?\n2. Do you approve this design at `/leads`?"' "$here/../engine/tests/contract/hooks/stop-background.json")"
goes_on() { : > "$log"; held_out="$(jq -c "$1" <<<"$stop" | bash "$here/track.sh" Stop 2>/dev/null)" || bad "exit of a question's Stop ($1)"
  jq -e '.decision=="block" and (.reason | contains("AskUserQuestion"))' <<<"$held_out" >/dev/null || bad "question not blocked ($1): $held_out"
  sleep 1; [ ! -s "$log" ] || bad "a blocked Stop was reported ($1): $(cat "$log")"; }
stops() { fire Stop "$(jq -c "$1" <<<"$stop")"; [ "$(sed -n 1p "$log")" = "hook stop" ] || bad "stop not reported ($1): $(cat "$log")"; }
goes_on .
goes_on '.last_assistant_message = "**Do you want A or B?** \n"'
stops '.stop_hook_active = true'
stops '.last_assistant_message = "What do you do now? Nothing."'
stops 'del(.last_assistant_message)'
stops '.turn_id = "x"'
stops '.agent = "pi"'
none Stop "$(jq -c --arg m "$main" '.cwd = $m' <<<"$stop")" "a question in the main checkout"
for flag in -p --print; do  # a parent whose command line is that of `claude -p`
  : > "$log"; held_out="$(bash -c 'bash "$1" Stop <<<"$2"; :' claude "$here/track.sh" "$stop" $flag 2>/dev/null)"
  for _ in $(seq 50); do [ -s "$log" ] && break; sleep 0.1; done
  [ -z "$held_out" ] && grep -q '^hook stop$' "$log" || bad "claude $flag: $held_out $(cat "$log")"
done
MUSTER_PANE=1 none Stop "$stop" "a question with MUSTER_PANE"
fire PostToolUse "{\"cwd\":\"$w\",\"tool_name\":\"request_user_input_async\"}"; [ "$(sed -n 1p "$log")" = "hook ask" ] || bad "ptu ask"
fire PostToolUse "{\"cwd\":\"$w\",\"tool_name\":\"Bash\"}"; [ "$(sed -n 1p "$log")" = "hook prompt" ] || bad "ptu prompt"
fire SubagentActivity "{\"cwd\":\"$w\",\"session_id\":\"s1\"}"; [ "$(sed -n 1p "$log")" = "hook prompt" ] || bad "subagent activity prompt"
fire PostToolUseFailure "{\"cwd\":\"$w\",\"tool_name\":\"Bash\"}"; [ "$(sed -n 1p "$log")" = "hook prompt" ] || bad "ptuf prompt"
fire Ask "{\"cwd\":\"$w\"}"; [ "$(sed -n 1p "$log")" = "hook ask" ] || bad "ask"
fire Stop "{\"cwd\":\"$w\",\"turn_id\":\"x\"}"; sed -n 2p "$log" | jq -e '.agent=="codex"' >/dev/null || bad "codex agent"
fire Stop "{\"cwd\":\"$w\",\"turn_id\":\"x\",\"agent\":\"mine\"}"; sed -n 2p "$log" | jq -e '.agent=="mine"' >/dev/null || bad "kept agent"
# address, in Detect order
addr() { fire Stop "{\"cwd\":\"$w\",\"pid\":$$}"; sed -n 2p "$log" | jq -c '.address // "none"'; }
[ "$(HC_TERMINAL_ID=t9 HERDR_ENV=1 HERDR_PANE_ID=p1 addr)" = '{"multiplexer":"herdr-core","pane":"t9"}' ] || bad "herdr-core address"
[ "$(HERDR_ENV=1 HERDR_PANE_ID=p1 ORCA_TERMINAL_HANDLE=h addr)" = '{"multiplexer":"herdr","pane":"p1"}' ] || bad "herdr address"
[ "$(ORCA_TERMINAL_HANDLE=h addr)" = '{"multiplexer":"orca","pane":"h"}' ] || bad "orca address"
[ "$(MUSTER_RELAY=r7 RELAY_TRACK="$w" addr)" = '{"multiplexer":"relay","pane":"r7"}' ] || bad "relay address"
[ "$(MUSTER_RELAY=r7 RELAY_TRACK="$w" HC_TERMINAL_ID=t9 addr)" = '{"multiplexer":"relay","pane":"r7"}' ] || bad "relay address wins over a terminal's"
[ "$(TMUX=/tmp/unused,1,0 TMUX_DETECTED=proof addr)" = '{"multiplexer":"tmux","pane":"proof"}' ] || bad "tmux address"
[ "$(TMUX=/tmp/unused,1,0 TMUX_DETECTED=proof ORCA_TERMINAL_HANDLE=stale addr)" = '{"multiplexer":"tmux","pane":"proof"}' ] || bad "tmux beats stale orca"
[ "$(addr)" = '"none"' ] || bad "no address"
rex='rex:{"b":1}'; rex_address='{"multiplexer":"rex","pane":"rex:{\"b\":1}"}'
[ "$(REX_BLOCK=b1 REX_DETECTED="$rex" addr)" = "$rex_address" ] || bad "rex address"
grep -q "^track --detect --multiplexer rex --agent claude --reporter $$\$" "$log.detect" || bad "rex detect call: $(cat "$log.detect")"
[ "$(REX_BLOCK=b1 REX_DETECTED="$rex" ORCA_TERMINAL_HANDLE=stale addr)" = "$rex_address" ] || bad "rex beats stale orca"
[ "$(REX_BLOCK=b1 addr)" = '"none"' ] || bad "unproven rex has no address"
[ "$(REX_BLOCK=b1 ORCA_TERMINAL_HANDLE=h addr)" = '{"multiplexer":"orca","pane":"h"}' ] || bad "unproven rex falls back"
: > "$log.detect"
[ "$(TMUX=/tmp/unused,1,0 TMUX_DETECTED=proof REX_BLOCK=b1 REX_DETECTED="$rex" addr)" = '{"multiplexer":"tmux","pane":"proof"}' ] || bad "proven tmux beats rex"
! grep -q -- '--multiplexer rex' "$log.detect" || bad "rex tried after tmux proved"
: > "$log.detect"
[ "$(TMUX=/tmp/unused,1,0 REX_BLOCK=b1 REX_DETECTED="$rex" addr)" = "$rex_address" ] || bad "rex after unproven tmux"
[ "$(sed -n 1p "$log.detect")" = "track --detect --agent claude --reporter $$" ] || bad "tmux not tried first: $(cat "$log.detect")"
[ "$(TMUX=/tmp/unused,1,0 REX_BLOCK=b1 ORCA_TERMINAL_HANDLE=h addr)" = '{"multiplexer":"orca","pane":"h"}' ] || bad "tmux and rex unproven fall back"
TMUX=/tmp/unused,1,0 REX_BLOCK=b1 none Stop "{\"cwd\":\"$w\",\"pid\":$$}" "neither tmux nor rex proven"
: > "$log.detect"
[ "$(MUSTER_RELAY=r7 RELAY_TRACK="$w" TMUX=/tmp/unused,1,0 REX_BLOCK=b1 REX_DETECTED="$rex" addr)" = '{"multiplexer":"relay","pane":"r7"}' ] || bad "relay wins over rex"
[ ! -s "$log.detect" ] || bad "relay ran a detect"
# a card with no kind: someone else's run
wt feat-b; gb="$(git -C "$t/feat-b" rev-parse --absolute-git-dir)"; echo '{"card":"t_x","issue":7}' > "$gb/muster-card.json"
none UserPromptSubmit "{\"cwd\":\"$t/feat-b\"}" "card with no kind"
wt feat-torn; torn_git="$(git -C "$t/feat-torn" rev-parse --absolute-git-dir)"
printf '%s' '{"card":' > "$torn_git/muster-card.json"
fire Stop "{\"cwd\":\"$t/feat-torn\"}"
[ "$(sed -n 1p "$log")" = "hook stop" ] || bad "torn link was discarded before the recovery hook: $(cat "$log")"
sed -n 2p "$log" | jq -e '.recover_link == true' >/dev/null || bad "the hook cannot recover the torn link"
# muster wrote no link: a branch a Sandboxed run holds
wt feat-c; gc="$(git -C "$t/feat-c" rev-parse --absolute-git-dir)"
NOLINK=1 fire UserPromptSubmit "{\"cwd\":\"$t/feat-c\"}"; sleep 1
[ "$(cat "$log")" = "track --cwd $t/feat-c" ] || bad "no link: only track expected: $(cat "$log")"
[ ! -e "$gc/muster-no-track" ] || bad "marker written into the git folder"
ls "$t"/forge-no-card-* >/dev/null 2>&1 || bad "marker missing outside the repository"
: > "$log"; printf '{"cwd":"%s"}' "$t/feat-c" | bash "$here/track.sh" Stop; sleep 1; [ ! -s "$log" ] || bad "second event reached muster"
# a session that moved into a worktree with cd (pi, omp, Codex) keeps its first folder: its terminal's forge.track label names the worktree
wt feat-m; printf '#!/usr/bin/env bash\n[ "$1" = get ] && printf %%s "$HCGET"\n' > "$t/bin/hc"; chmod +x "$t/bin/hc"
owner_pid=$$
owner_start="$(LC_ALL=C TZ=UTC0 ps -o lstart= -p "$owner_pid" | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')"
owner="$(jq -cn --arg path "$t/feat-m" --argjson pid "$owner_pid" --arg started "$owner_start" '$ARGS.named')"
moved="$(jq -cn --arg path "$t/feat-m" --arg owner "$owner" --argjson pid "$owner_pid"   '{labels: {"forge.track": $path, "forge.track-owner": $owner}, foreground: {pid: $pid}}')"
HCGET="$moved" HC_TERMINAL_ID=t9 fire Stop "{\"cwd\":\"$main\",\"agent\":\"omp\",\"pid\":$owner_pid}"
[ "$(sed -n 1p "$log")" = "track --cwd $t/feat-m" ] && [ "$(sed -n 2p "$log")" = "hook stop" ] || bad "moved session: $(cat "$log")"
sed -n 3p "$log" | jq -e '.cwd=="'"$t/feat-m"'" and .agent=="omp" and .address.pane=="t9"' >/dev/null || bad "moved session payload: $(sed -n 3p "$log")"
HCGET="$moved" HC_TERMINAL_ID=t9 fire Stop "{\"cwd\":\"$w\",\"agent\":\"omp\",\"pid\":$owner_pid}"
sed -n 2p "$log" | jq -e '.cwd=="'"$t/feat-m"'"' >/dev/null || bad "a visit changed the bound track"
real_ps="$(command -v ps)"
cat > "$t/bin/ps" <<'EOF'
#!/usr/bin/env bash
if [ "$1 $2" = "-o ppid=" ]; then
  printf '%s %s\n' "$OWNER_PID" "${HOOK_PARENT:-/bin/bash}"
else
  exec "$REAL_PS" "$@"
fi
EOF
chmod +x "$t/bin/ps"; export OWNER_PID="$owner_pid" REAL_PS="$real_ps"
BOUND_TRACK="$t/feat-bound" ORCA_TERMINAL_HANDLE=h fire Stop "{\"cwd\":\"$main\",\"agent\":\"codex\",\"turn_id\":\"owner\"}"
grep -q '"native_reporter":' "$log" || bad "Codex native wrapper did not preserve reporter"
sed -n 2p "$log" | jq -e --argjson pid "$owner_pid" '.pid == $pid' >/dev/null || bad "Codex native wrapper did not report pid"
HCGET="$moved" HC_TERMINAL_ID=t9 fire Stop "{\"cwd\":\"$w\",\"agent\":\"codex\",\"turn_id\":\"owner\"}"
sed -n 2p "$log" | jq -e --argjson pid "$owner_pid" '.pid == $pid' >/dev/null || bad "Codex shell wrapper did not prove its owner"
HCGET="$moved" HC_TERMINAL_ID=t9 HOOK_PARENT=codex none Stop "{\"cwd\":\"$w\",\"agent\":\"codex\",\"turn_id\":\"nested\"}" "unproven Codex hook"
rm "$t/bin/ps"
# a server-started Codex (codex-start.sh, or the engine): the hook runs under `codex app-server … --listen unix://<socket>`, the child of
# the Codex screen; the reporter walks through that one server to the screen, and the event carries the server's address
server_pid=$(sleep 30 >/dev/null 2>&1 & echo $!)  # not a job of this shell: its end prints nothing
sock="$t/codex-0123.sock"
cat > "$t/bin/ps" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  "-o ppid= -o comm= -p $SERVER_PID") printf '%s /opt/homebrew/bin/codex\n' "$OWNER_PID" ;;
  "-o ppid= -o comm= -p "*) printf '%s /bin/sh\n' "$SERVER_PID" ;;
  "-ww -o command= -p $SERVER_PID") printf '%s\n' "$SERVER_LINE" ;;
  "-ww -o command= -p $OWNER_PID") printf '%s\n' "$SCREEN_LINE" ;;
  "-o comm= -p $OWNER_PID") printf '/opt/homebrew/bin/codex\n' ;;
  *) exec "$REAL_PS" "$@" ;;
esac
EOF
chmod +x "$t/bin/ps"
export SCREEN_LINE="codex --remote unix://$sock --dangerously-bypass-approvals-and-sandbox -m x -- fix the login" \
  SERVER_PID="$server_pid" SOCK="$sock" SERVER_LINE="codex app-server -c check_for_update_on_startup=false -c model=\"x\" --listen unix://$sock"
HCGET="$moved" HC_TERMINAL_ID=t9 fire Stop "{\"cwd\":\"$w\",\"agent\":\"codex\",\"turn_id\":\"owner\"}"
sed -n 2p "$log" | jq -e --argjson pid "$owner_pid" --argjson s "$server_pid" --arg sock "$sock" \
  '.pid == $pid and .codex.pid == $s and .codex.socket == $sock and (.codex.started | length > 0)' >/dev/null \
  || bad "a server-started Codex hook: $(sed -n 2p "$log")"
# the screen's first prompt (after "--", on the same ps line) may hold the words "codex app-server"
SCREEN_LINE="codex --remote unix://$sock --dangerously-bypass-approvals-and-sandbox -- start codex app-server now" HCGET="$moved" \
  HC_TERMINAL_ID=t9 fire Stop "{\"cwd\":\"$w\",\"agent\":\"codex\",\"turn_id\":\"owner\"}"
sed -n 2p "$log" | jq -e --argjson s "$server_pid" '.codex.pid == $s' >/dev/null || bad "a prompt with app-server in it: $(sed -n 2p "$log")"
SCREEN_LINE="codex app-server --listen unix://$sock" HCGET="$moved" HC_TERMINAL_ID=t9 \
  none Stop "{\"cwd\":\"$w\",\"agent\":\"codex\",\"turn_id\":\"owner\"}" "a server whose parent is a server"
SERVER_LINE="codex app-server --listen unix://$sock --listen unix://$sock" HCGET="$moved" HC_TERMINAL_ID=t9 \
  none Stop "{\"cwd\":\"$w\",\"agent\":\"codex\",\"turn_id\":\"owner\"}" "a second listen is no server of ours"
SERVER_LINE="codex app-server proxy --sock $sock" HCGET="$moved" HC_TERMINAL_ID=t9 \
  none Stop "{\"cwd\":\"$w\",\"agent\":\"codex\",\"turn_id\":\"owner\"}" "another app-server command"
kill "$server_pid" 2>/dev/null; rm "$t/bin/ps"
HCGET="$moved" HC_TERMINAL_ID=t9 fire PostToolUse "{\"cwd\":\"$w\",\"agent\":\"omp\",\"pid\":$owner_pid,\"agent_id\":\"child\"}"
grep -q '^hook prompt$' "$log" && grep -q '"agent_id":"child"' "$log" || bad "child's tool event under a native binding not reported: $(cat "$log")"
HCGET="$moved" HC_TERMINAL_ID=t9 fire PermissionRequest "{\"cwd\":\"$w\",\"agent\":\"omp\",\"pid\":$owner_pid,\"agent_id\":\"child\"}"
grep -q '^hook ask$' "$log" && grep -q '"agent_id":"child"' "$log" || bad "child's permission request under a native binding not reported: $(cat "$log")"
HCGET="$(jq -c '.foreground.pid += 1' <<<"$moved")" HC_TERMINAL_ID=t9 none Stop "{\"cwd\":\"$main\",\"agent\":\"omp\"}" "replacement process"
HCGET="$(jq -c '.labels["forge.track-owner"] = "bad JSON"' <<<"$moved")" HC_TERMINAL_ID=t9 none Stop "{\"cwd\":\"$main\",\"agent\":\"omp\"}" "unreadable proof"
HCGET='{"labels":{}}' HC_TERMINAL_ID=t9 none Stop "{\"cwd\":\"$main\",\"agent\":\"omp\"}" "main checkout, no label"
HCGET="$moved" none Stop "{\"cwd\":\"$main\",\"agent\":\"omp\"}" "label with no terminal"
HCGET="$moved" HC_TERMINAL_ID=t9 MUSTER_RELAY=r7 none Stop "{\"cwd\":\"$main\",\"agent\":\"omp\"}" "relay without owner"
MUSTER_RELAY=r7 none Stop "{\"cwd\":\"$w\",\"agent\":\"omp\"}" "inherited relay without owner"
# a Codex on the relay names no process in its payload, and the relay refuses an event with none
MUSTER_RELAY=r7 RELAY_TRACK="$w" fire Stop "{\"cwd\":\"$w\",\"agent\":\"codex\",\"pid\":42}"
sed -n 2p "$log" | jq -e '.pid == 42' >/dev/null || bad "Codex payload pid changed"
MUSTER_RELAY=r7 RELAY_TRACK="$w" fire Stop "{\"cwd\":\"$w\",\"turn_id\":\"x\"}"
sed -n 2p "$log" | jq -e '.agent == "codex" and (.pid | type == "number" and . > 1)' >/dev/null || bad "a relay Codex event has no pid: $(cat "$log")"
MUSTER_RELAY=r7 RELAY_TRACK="$w" fire Stop "{\"cwd\":\"$w\",\"agent\":\"omp\"}"
sed -n 2p "$log" | jq -e 'has("pid") | not' >/dev/null || bad "another agent's event got a pid"
wt feat-visit
MUSTER_RELAY=r7 RELAY_TRACK="$w" fire Stop "{\"cwd\":\"$t/feat-visit\"}"
[ "$(sed -n 1p "$log")" = "hook stop" ] || bad "a relay visit tried to create a run: $(cat "$log")"
sed -n 2p "$log" | jq -e '.cwd=="'"$w"'"' >/dev/null || bad "a visit changed the relay hook cwd"
enter='{"tool_name":"EnterWorktree","cwd":"'"$w"'","tool_response":{"worktreePath":"'"$t/feat-visit"'"}}'
MUSTER_RELAY=r7 RELAY_TRACK="$w" held PostToolUse "$enter"
[ "$(head -1 "$log")" = "relay track r7 --cwd $t/feat-visit" ] || bad "EnterWorktree did not move before returning"
grep -Fxq "track --cwd $t/feat-visit" "$log" || bad "entry reported on old track"
[ -z "$held_out" ] || bad "entry printed output"
MUSTER_RELAY=r7 RELAY_TRACK="$w" BUSY=1 held PostToolUse "$enter"
[ "$(cat "$log")" = "relay track r7 --cwd $t/feat-visit" ] || bad "reported a refused move"
MUSTER_RELAY=r7 RELAY_TRACK="$w" fire PostToolUseFailure "$enter"
! grep -q '^relay track' "$log" || bad "failed entry moved the relay"
MUSTER_RELAY=r7 RELAY_TRACK="$w" fire PostToolUse "$(jq '.agent_id="child"' <<<"$enter")"
! grep -q '^relay track' "$log" || bad "helper moved the relay"
# main checkout, routing off, MUSTER_PANE
none UserPromptSubmit "{\"cwd\":\"$main\"}" "main checkout"
mkdir -p "$t/off/.claude"; git -C "$t/off" init -q -b main; printf 'routing: off\n' > "$t/off/.claude/dev-loop.md"; $g -C "$t/off" add -f .claude; $g -C "$t/off" commit -qm a
git -C "$t/off" worktree add -q -b feat-o "$t/feat-o"
BOUND_TRACK="$t/feat-o" ORCA_TERMINAL_HANDLE=h none Stop "{\"cwd\":\"$w\",\"agent\":\"pi\",\"pid\":$$}" "native bound repository routing off"
none UserPromptSubmit "{\"cwd\":\"$t/feat-o\"}" "routing off"
HCGET="$moved" HC_TERMINAL_ID=t9 fire Stop "{\"cwd\":\"$t/off\",\"agent\":\"omp\",\"pid\":$owner_pid}"
sed -n 2p "$log" | jq -e '.cwd=="'"$t/feat-m"'"' >/dev/null || bad "a visit to a routing-off checkout suppressed its owner's binding"
off_owner="$(jq -c --arg path "$t/feat-o" '.labels["forge.track"] = $path | .labels["forge.track-owner"] |= (fromjson | .path = $path | tojson)' <<<"$moved")"
HCGET="$off_owner" HC_TERMINAL_ID=t9 none Stop "{\"cwd\":\"$w\",\"agent\":\"omp\",\"pid\":$owner_pid}" "the bound repository has routing off"
git -C "$t/off" worktree add -q -b feat-o-existing "$t/feat-o-existing"
existing_git="$(git -C "$t/feat-o-existing" rev-parse --absolute-git-dir)"
printf '%s\n' '{"card":"t_1","kind":"full-access"}' > "$existing_git/muster-card.json"
HCGET="$(jq -cn --arg cwd "$t/feat-o-existing" '{cwd: $cwd, labels: {}}')" HC_TERMINAL_ID=t9   none Stop "{\"cwd\":\"$w\",\"agent\":\"omp\"}" "routing off, unbound linked checkout with an existing card"
none Stop "$(jq -c --arg o "$t/feat-o-existing" '.cwd = $o' <<<"$stop")" "a question with routing off"
MUSTER_RELAY=r7 RELAY_TRACK="$t/feat-o-existing" none Stop "{\"cwd\":\"$w\"}" "routing off, relay binding with an existing card"
HCGET='{"labels":{}}' HC_TERMINAL_ID=t9 none Stop "{\"cwd\":\"$t/off\",\"agent\":\"omp\"}" "routing off, unbound main checkout"
go="$(git -C "$t/feat-o" rev-parse --absolute-git-dir)"; [ ! -e "$go/muster-no-track" ] || bad "routing off: marker in the git folder"
# Routing-off owners suppress activity and skill entry even with an existing link.
echo '{"card":"t_1","kind":"full-access"}' > "$go/muster-card.json"
none SubagentActivity "{\"cwd\":\"$t/feat-o\",\"agent\":\"pi\",\"skill_entry\":\"plan\"}" "skill entry with routing off"
none UserPromptSubmit "{\"cwd\":\"$t/feat-o\",\"prompt\":\"/forge:plan\"}" "native prompt with routing off"
# A settings change takes effect immediately on the same checkout.
printf 'routing: off\ntracking: on\n' > "$t/off/.claude/dev-loop.md"
$g -C "$t/off" add -f .claude/dev-loop.md; $g -C "$t/off" commit -qm tracking
BOUND_TRACK="$t/feat-o" ORCA_TERMINAL_HANDLE=h fire Stop "{\"cwd\":\"$w\",\"agent\":\"pi\",\"pid\":$$}"
grep -q '"native_track":true' "$log" || bad "tracking-on bound owner did not report"
printf 'routing: on\ntracking: off\n' > "$t/feat-o/.claude/dev-loop.md"
$g -C "$t/feat-o" add -f .claude/dev-loop.md; $g -C "$t/feat-o" commit -qm override
out="$(printf '%s' "$(jq -c --arg o "$t/feat-o" '.cwd = $o' <<<"$stop")" | bash "$here/track.sh" Stop)"
[ -n "$out" ] || bad "tracking-on Claude question was not retried"
fire Stop "{\"cwd\":\"$t/feat-o\",\"agent\":\"pi\"}"
grep -q '^hook stop$' "$log" || bad "tracking opt-in did not take effect"
printf 'routing: on\ntracking: off\n' > "$t/off/.claude/dev-loop.md"
$g -C "$t/off" add -f .claude/dev-loop.md; $g -C "$t/off" commit -qm off
none Stop "$(jq -c --arg o "$t/feat-o" '.cwd = $o' <<<"$stop")" "tracking off with routing on does not retry"
wt feat-d; MUSTER_PANE=1 none UserPromptSubmit "{\"cwd\":\"$t/feat-d\"}" "MUSTER_PANE"
# a Claude session's inbox: opened after the routing check, reported once the reader wrote ready.json
rp="$(cd "$t" && pwd -P)"; pd="$rp/data/inbox/4242"; wt feat-i
CLAUDE_PLUGIN_DATA="$rp/data" CLAUDE_PID=4242 fire UserPromptSubmit "{\"cwd\":\"$t/feat-i\"}"
[ -d "$pd/in" ] && [ -d "$pd/out" ] || bad "inbox folders not made"
[ "$(stat -f %Lp "$pd/in" "$pd/out" "$pd" "$rp/data/inbox" 2>/dev/null | sort -u)" = 700 ] || bad "inbox folder modes"
grep '^{' "$log" | jq -e 'has("inbox")|not' >/dev/null || bad "inbox key before ready.json: $(cat "$log")"
: > "$pd/out/ready.json"
CLAUDE_PLUGIN_DATA="$rp/data" CLAUDE_PID=4242 fire Stop "{\"cwd\":\"$t/feat-i\"}"
sed -n 2p "$log" | jq -e '.inbox=="'"$pd/in"'" and .outbox=="'"$pd/out"'"' >/dev/null || bad "inbox keys: $(cat "$log")"
rm -rf "$rp/data"
CLAUDE_PLUGIN_DATA="$rp/data" CLAUDE_PID=4242 fire Stop "{\"cwd\":\"$t/feat-i\",\"turn_id\":\"x\"}"
[ ! -e "$rp/data" ] || bad "a Codex payload made an inbox"
sed -n 2p "$log" | jq -e 'has("inbox")|not' >/dev/null || bad "a Codex payload got inbox keys"
CLAUDE_PLUGIN_DATA="$rp/data" CLAUDE_PID=12x fire Stop "{\"cwd\":\"$t/feat-i\"}"
[ ! -e "$rp/data" ] || bad "a bad pid made an inbox"
CLAUDE_PLUGIN_DATA="$rp/data" CLAUDE_PID=4242 none UserPromptSubmit "{\"cwd\":\"$t/feat-o\"}" "inbox with routing off"
[ ! -e "$rp/data" ] || bad "routing off made an inbox"
CLAUDE_PLUGIN_DATA="$rp/data" CLAUDE_PID=4242 MUSTER_PANE=1 none UserPromptSubmit "{\"cwd\":\"$t/feat-i\"}" "inbox with MUSTER_PANE"
[ ! -e "$rp/data" ] || bad "MUSTER_PANE made an inbox"
# no muster, no jq
out="$(printf '{"cwd":"%s"}' "$w" | PATH="/usr/bin:/bin" bash "$here/track.sh" Stop 2>&1)"; [ $? -eq 0 ] && [ -z "$out" ] || bad "no muster: $out"
mkdir -p "$t/nojq"; ln -s "$(command -v bash)" "$t/nojq/bash"; ln -s "$t/bin/muster" "$t/nojq/muster"
out="$(printf '{}' | PATH="$t/nojq" "$t/nojq/bash" "$here/track.sh" Stop 2>&1)"; [ $? -eq 0 ] && [ -z "$out" ] || bad "no jq: $out"
# hooks.json names exactly the six events
jq -e '.hooks.PermissionRequest[0].hooks[0].timeout == 86400' "$here/hooks.json" >/dev/null || bad "hooks.json timeout"
jq -e '.hooks | keys == ["PermissionRequest","PostToolUse","SessionEnd","SessionStart","Stop","UserPromptSubmit"]' "$here/hooks.json" >/dev/null || bad "hooks.json events"
# a Claude-only event goes in claude-hooks.json, which only Claude's manifest names: Codex 0.175 knows no PostToolUseFailure
jq -e '.hooks | keys == ["PostToolUseFailure", "SubagentStop"]' "$here/claude-hooks.json" >/dev/null || bad "claude-hooks.json events"
jq -e '.hooks == "./hooks/claude-hooks.json"' "$here/../.claude-plugin/plugin.json" >/dev/null || bad "claude manifest hooks"
# Codex (0.175 and 0.177) knows only these two keys in a hooks file: with any other it refuses the whole file and runs none of its hooks
jq -e 'keys - ["description","hooks"] == []' "$here/hooks.json" >/dev/null || bad "hooks.json holds a key Codex refuses"
# so forge's one hooks module (the inbox reader), which only Claude Code loads, is named in claude-hooks.json
jq -e '.modules == ["./forge.js"]' "$here/claude-hooks.json" >/dev/null || bad "claude-hooks.json modules"
jq -e 'has("hooks") | not' "$here/../.codex-plugin/plugin.json" >/dev/null || bad "codex manifest hooks"
exit $fail
