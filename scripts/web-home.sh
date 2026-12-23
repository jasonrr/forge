#!/usr/bin/env bash
# Opens web Home in terminal-browser in this pane, on the page for the folder the pane started in.
# The forge keys in Herdr run it (scripts/install-herdr-mod.sh writes them). usage: web-home.sh <address> home|start|track
set -uo pipefail
PATH="$PATH:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin" # a key's pane may start with a short PATH
die() { echo "web-home: $1" >&2; read -r -p "Press Enter to close. " _ || true; exit 1; }
[ $# -eq 2 ] || die "usage: web-home.sh <address> home|start|track"
url="$1" page="$2"
while [ "${url%/}" != "$url" ]; do url="${url%/}"; done
# root is the common git folder less /.git, as web Home finds it (home/load.js), so a bare repository matches too
# enc walks bytes (LC_ALL=C, only inside it, so terminal-browser keeps the person's locale); "& 255" because bash 3.2 sign-extends a byte over 0x7F
enc() { local LC_ALL=C s="$1" out="" c i n; for ((i = 0; i < ${#s}; i++)); do c="${s:i:1}"; case "$c" in [A-Za-z0-9._~/-]) out+="$c" ;; *) printf -v n '%d' "'$c"; printf -v c '%%%02X' $((n & 255)); out+="$c" ;; esac; done; printf '%s' "$out"; }
root="" here=""
if common="$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null)"; then root="${common%/.git}"; here="$(git rev-parse --show-toplevel 2>/dev/null)"; fi
repo=""; [ -z "$root" ] || repo="?repo=$(enc "$root")"
case "$page" in
  home) path="/$repo" ;;
  start) path="/start$repo" ;;
  track) if [ -n "$here" ] && [ "$here" != "$root" ]; then path="/track?repo=$(enc "$root")&path=$(enc "$here")"; else path="/$repo"; fi ;;
  *) die "unknown page '$page' (home, start or track)" ;;
esac
# The mark: this Home is shown inside Herdr, so its Open agent can show the agent's terminal (home/app/main.js keeps it for the tab)
case "$path" in *\?*) path+="&in=herdr" ;; *) path+="?in=herdr" ;; esac
tb="$(command -v terminal-browser)" || die "terminal-browser not found on PATH"
# A new Herdr terminal answers the graphics check "no" at first (docs/learnings/multiplexers.md, show-pane-graphics-race).
export PIXEL_SKIP_GRAPHICS_CHECK=1
exec "$tb" open "$url$path"
