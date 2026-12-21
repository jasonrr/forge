#!/bin/sh
# Starts Codex with a Codex app-server of its own in this one pane, so a process outside the agent can send to it with
# no typed input (design docs/decisions/2026-12-20-agent-inbox-no-typed-input.md, stage 3b).
#   sh codex-start.sh codex [codex options] [-- first prompt]
# The server gets every "-c <value>" pair found before "--", in order: hooks and settings given only to the screen are
# ignored for what runs in the server (seen live 2026-12-20). The screen gets "--remote <socket>" and then every
# argument, byte for byte, except "--no-daemon" before "--": Codex refuses --no-daemon with --remote (seen live
# 2026-12-21), and a server of its own already keeps this Codex off the shared one. The server is a child of this
# shell, so after the exec it is a child of the Codex screen, in its process group.
# The screen also gets --dangerously-bypass-hook-trust, once (the human's decision of 2026-12-21; the engine does the
# same): else each change of the forge plugin opens "Hooks need review" and the first prompt waits there. It means
# that hooks checked into the repository (.codex/) run too without Codex asking.
# Run it as a pane's start command. Never type its lines into an interactive shell: job control would move the server
# to a process group of its own.
case ${1##*/} in codex) ;; *) echo "codex-start.sh: the first argument must be the codex program" >&2; exit 2 ;; esac
# When the screen ends and the pane's shell stays, its server stays too, with parent pid 1 (seen live 2026-12-21). Its
# screen is gone for good then, because the server only ever was that screen's child. So end every such left-over
# server of this user (exactly the command line below sends, on an fcx folder) and remove its folder.
# Cut test: without this, each quit Codex leaves a server running for ever, and a sender could put a message in a
# thread that no pane shows. Folders of servers that died with their pane stay until the system cleans /tmp.
me=$(id -u)
ps -A -ww -o uid= -o pid= -o ppid= -o command= | while read -r uid pid ppid command; do
  [ "$uid" = "$me" ] && [ "$ppid" = 1 ] || continue
  old=$(printf '%s\n' "$command" |
    sed -nE 's#^([^ ]*/)?codex app-server (-c .* )?--listen unix://(/tmp/fcx\.[A-Za-z0-9]+)/s$#\3#p')
  [ -n "$old" ] && kill "$pid" 2>/dev/null && rm -rf "$old"
done
# A short folder (a socket path is at most 104 bytes on a Mac), new and 0700 on every start.
dir=$(mktemp -d /tmp/fcx.XXXXXX) || exit 1
sock=$dir/s
(
  program=$1
  shift
  n=$#
  prev=
  for a do  # the -c pairs before "--", after the original arguments; then the originals are shifted away
    if [ "$prev" = -c ]; then set -- "$@" -c "$a"; prev=; continue; fi
    [ "$a" = -- ] && break
    prev=$a
  done
  shift "$n"
  exec "$program" app-server "$@" --listen "unix://$sock"
) > "$dir/log" 2>&1 < /dev/null &
server=$!
trap 'kill "$server" 2>/dev/null; rm -rf "$dir"; exit 130' INT TERM HUP  # a background job of sh ignores Ctrl-C: end it here
n=0
until [ -S "$sock" ]; do
  n=$((n + 1))
  if [ "$n" -gt 300 ] || ! kill -0 "$server" 2>/dev/null; then  # 30 s, or the server ended
    cat "$dir/log" >&2
    kill "$server" 2>/dev/null
    rm -rf "$dir"
    exit 1
  fi
  sleep 0.1
done
program=$1
shift
n=$#
prev=
after=
for a do  # every argument again, without --no-daemon and the hook-trust flag before "--"
  if [ -z "$after" ] && [ "$prev" != -c ]; then
    case $a in --no-daemon|--dangerously-bypass-hook-trust) continue ;; esac
    [ "$a" = -- ] && after=1
  fi
  prev=$a
  set -- "$@" "$a"
done
shift "$n"
trap - INT TERM HUP
exec "$program" --remote "unix://$sock" --dangerously-bypass-hook-trust "$@"
