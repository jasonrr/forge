#!/usr/bin/env bash
# Installs Web Home as a launchd agent (macOS): starts at login, restarts on exit. --remove undoes it.
set -euo pipefail
usage() { echo "usage: install-home.sh [--allow <tailscale login>[,<login>]] [--port <n>] [--name <tailnet name>] [--multiplexer herdr-app|relay] [--link <name>=<address>]... | --remove" >&2; exit 2; }
port=8801 allow="" name="" multiplexer="" remove=0 links=()
while [ $# -gt 0 ]; do
  case "$1" in
    --allow) [ $# -ge 2 ] || usage; allow="$2"; shift 2 ;;
    --port) [ $# -ge 2 ] || usage; port="$2"; shift 2 ;;
    --name) [ $# -ge 2 ] || usage; name="$2"; shift 2 ;;
    --multiplexer) [ $# -ge 2 ] || usage; multiplexer="$2"; shift 2 ;;
    --link) [ $# -ge 2 ] || usage; [[ "$2" =~ ^[A-Za-z0-9._-]+=https?://[^[:space:]]+$ ]] || usage; links+=("$2"); shift 2 ;;
    --remove) remove=1; shift ;;
    *) usage ;;
  esac
done
[ -z "$multiplexer" ] || [ "$multiplexer" = herdr-app ] || [ "$multiplexer" = relay ] || usage
[[ "$port" =~ ^[0-9]+$ ]] && [ "$port" -ge 1 ] && [ "$port" -le 65532 ] || usage
tport=$((port + 1))
rport=$((port + 3))
label=com.forge.home
plist="$HOME/Library/LaunchAgents/$label.plist"
uid=$(id -u)
log="$HOME/Library/Logs/forge-home.log"

if [ "$remove" = 1 ]; then
  launchctl bootout "gui/$uid/$label" 2>/dev/null || true
  rm -f "$plist"
  echo "Removed. Web Home is off."
  if command -v tailscale >/dev/null; then echo "To stop sharing it: tailscale serve --https=<port + 1> off, then tailscale serve --https=<port + 3> off"; fi
  exit 0
fi

node=$(command -v node) || { echo "install-home.sh: node is not on the PATH" >&2; exit 1; }
here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [ -n "${FORGE_HOME_ROOT:-}" ]; then
  root="$FORGE_HOME_ROOT"
elif [ "$here" -ef "$HOME/.local/share/forge/app" ] && [ ! -L "$HOME/.local/share/forge/app" ] && [ -f "$here/.forge-revision" ]; then
  root="$here"
else
  common="$(for name in ${!GIT_@}; do unset "$name"; done; git -C "$here" rev-parse --path-format=absolute --git-common-dir)"
  root="${common%/.git}"
fi
server="$root/home/server.js"
[ -f "$server" ] || { echo "install-home.sh: $server is not there yet; merge and pull the main checkout first" >&2; exit 1; }

# The server's own rule for each --link, so a plist never makes it exit 2 at start and launchd restart it in a loop.
if [ ${#links[@]} -gt 0 ]; then
  lk=(); for l in "${links[@]}"; do lk+=(--link "$l"); done
  "$node" --input-type=module -e 'const { linksOf } = await import(process.argv[2]); linksOf(process.argv.slice(3));' -- linksOf "$server" "${lk[@]}" >/dev/null 2>&1 || usage
fi

origin=""
if [ -n "$allow" ]; then
  if [ -z "$name" ]; then
    name="$( (tailscale status --json 2>/dev/null || true) | "$node" -e 'let s="";process.stdin.on("data",(d)=>s+=d).on("end",()=>{process.stdout.write((JSON.parse(s).Self.DNSName||"").replace(/\.$/,""))})' 2>/dev/null || true)"
  fi
  [ -n "$name" ] || { echo "install-home.sh: cannot read the tailnet name; give --name <name>" >&2; exit 1; }
  origin="https://$name:$tport"
fi

x() { local s="$1"; s="${s//&/&amp;}"; s="${s//</&lt;}"; printf '%s' "${s//>/&gt;}"; }
args=("$node" "$server" --port "$port")
[ -z "$multiplexer" ] || args+=(--multiplexer "$multiplexer")
if [ ${#links[@]} -gt 0 ]; then for l in "${links[@]}"; do args+=(--link "$l"); done; fi
if [ -n "$allow" ]; then args+=(--allow "$allow" --origin "$origin"); elif [ -n "$name" ]; then args+=(--name "$name"); fi
mkdir -p "$(dirname "$plist")" "$(dirname "$log")"
{
  echo '<?xml version="1.0" encoding="UTF-8"?>'
  echo '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">'
  echo '<plist version="1.0"><dict>'
  echo "<key>Label</key><string>$(x "$label")</string>"
  echo '<key>ProgramArguments</key><array>'
  for a in "${args[@]}"; do echo "<string>$(x "$a")</string>"; done
  echo '</array>'
  echo '<key>EnvironmentVariables</key><dict>'
  echo "<key>PATH</key><string>$(x "$PATH")</string>"
  echo "<key>HOME</key><string>$(x "$HOME")</string>"
  for v in PI_PROVIDER PI_MODEL HERDR_APP_HOME; do
    [ -z "${!v:-}" ] || echo "<key>$v</key><string>$(x "${!v}")</string>"
  done
  echo '</dict>'
  echo '<key>RunAtLoad</key><true/><key>KeepAlive</key><true/>'
  echo "<key>StandardOutPath</key><string>$(x "$log")</string>"
  echo "<key>StandardErrorPath</key><string>$(x "$log")</string>"
  echo '</dict></plist>'
} > "$plist"

launchctl bootout "gui/$uid/$label" 2>/dev/null || true
for _ in 1 2 3 4 5 6 7 8 9 10; do launchctl print "gui/$uid/$label" >/dev/null 2>&1 || break; sleep 0.3; done
launchctl bootstrap "gui/$uid" "$plist" || { echo "install-home.sh: launchctl could not start the agent (see above)" >&2; exit 1; }

echo "Web Home runs at http://127.0.0.1:$port (it starts at login). Log: $log"
if [ -n "$allow" ]; then
  echo "For your other devices, run these once (the second is the Release page):"
  echo "  tailscale serve --bg --https=$tport http://127.0.0.1:$tport"
  echo "  tailscale serve --bg --https=$rport http://127.0.0.1:$rport"
  echo "Then open https://$name:$tport"
fi
