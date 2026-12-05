#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
home="$tmp/home/data"
prof="$tmp/hermes/profiles/p1/plugin-data/muster"
for root in "$home" "$prof"; do
  mkdir -p "$root/ledger/board" "$root/decisions/archive" "$root/runs/t_1" "$root/release/untold"
  echo '{"id": "t_1", "x": 1}' > "$root/ledger/board/t_1.json"
  echo '{"id": "a", "ledger": "t_1", "kind": "build"}' > "$root/decisions/a.json"
  echo '{"id": "b", "ledger": "t_1", "kind": "design"}' > "$root/decisions/archive/b.json"
  echo '{"ledger": "t_1", "state": "open"}' > "$root/runs/t_1/conversation.json"
  echo '{"ledger": "t_1", "key": "k"}' > "$root/release/untold/n.json"
  printf '{bad' > "$root/decisions/bad.json"
done
for _ in 1 2; do
  MUSTER_HOME="$tmp/home" HERMES_HOME="$tmp/hermes" bash scripts/renames/ledger.sh >/dev/null 2>&1
done
for root in "$home" "$prof"; do
  jq -e '.id == "t_1" and .x == 1' "$root/cards/board/t_1.json" >/dev/null
  [ ! -e "$root/ledger" ] || { echo "the ledger folder is still there in $root" >&2; exit 1; }
  jq -e '.run_card == "t_1" and .kind == "build" and (has("ledger") | not)' "$root/decisions/a.json" >/dev/null
  jq -e '.run_card == "t_1" and .kind == "design" and (has("ledger") | not)' "$root/decisions/archive/b.json" >/dev/null
  jq -e '.run_card == "t_1" and .state == "open" and (has("ledger") | not)' "$root/runs/t_1/conversation.json" >/dev/null
  jq -e '.run_card == "t_1" and .key == "k" and (has("ledger") | not)' "$root/release/untold/n.json" >/dev/null
  [ "$(cat "$root/decisions/bad.json")" = '{bad' ]
done
echo "ledger.test.sh: OK"
