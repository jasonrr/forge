#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
d="$tmp/home/data"
mkdir -p "$d/runs/t_3" "$d/runs/t_1" "$d/runs/t_0" "$d/intake/t_2" "$d/workspaces" "$d/ledger/muster" "$d/decisions/archive" "$tmp/hermes/profiles/p1" "$tmp/home2"
printf 'host="orca"\nrepos = ["a/b"]\n' > "$tmp/home/config.toml"
yaml='plugins:
  enabled: [muster]
  entries:
    muster:
      settings:
        approver_login: me
        host: herdr-core
        board: muster
server:
  host: example.org
'
printf '%s' "$yaml" > "$tmp/hermes/config.yaml"
printf '%s' "$yaml" > "$tmp/hermes/profiles/p1/config.yaml"
echo '{"launch": {"host": "orca"}, "host_blocked": true, "title": "x"}' > "$d/runs/t_1/run.json"
printf '{bad' > "$d/runs/t_0/run.json"
echo '{"launch": {"host": "herdr-core"}}' > "$d/intake/t_2/launch.json"
echo '{"kind": "analysis", "host": "orca"}' > "$d/workspaces/w.json"
echo '{"id": "t_00000001", "comments": [{"body": "muster links: {\"card\": \"t_00000001\", \"host\": \"orca\"}", "created_at": 1}, {"body": "a host: orca note", "created_at": 2}]}' > "$d/ledger/muster/t_00000001.json"
echo '{"step": "coder", "sessions": [{"host": "orca", "pane": "p1"}, {"launch": {"host": "herdr-core"}, "host_blocked": true}], "orchestrator": {"host": "orca", "role": "orchestrator"}}' > "$d/runs/t_3/pipeline.json"
echo '{"id": "r1", "run": {"host": "orca", "card": "t_3"}, "status": "open"}' > "$d/decisions/r1.json"
echo '{"id": "r2", "run": {"host": "herdr-core"}, "status": "done"}' > "$d/decisions/archive/r2.json"
echo '{"id": "r3", "run": {"host": "orca", "multiplexer": "herdr"}}' > "$d/decisions/r3.json"
printf '\tmultiplexer = "x"\n  host = "orca"\n' > "$tmp/home2/config.toml"
git init -q "$tmp/repo"
git -C "$tmp/repo" -c user.name=t -c user.email=t@t commit -q --allow-empty -m init
git -C "$tmp/repo" worktree add -q -b w "$tmp/wt"
card="$(git -C "$tmp/wt" rev-parse --absolute-git-dir)/muster-card.json"
echo '{"card": "t_00000001", "host": "orca"}' > "$card"
for _ in 1 2; do
  MUSTER_HOME="$tmp/home" HERMES_HOME="$tmp/hermes" bash scripts/renames/host.sh "$tmp/repo" >/dev/null 2>&1
done
[ "$(cat "$tmp/home/config.toml")" = "$(printf 'multiplexer="orca"\nrepos = ["a/b"]')" ]
want=${yaml/        host: herdr-core/        multiplexer: herdr-core}
[ "$(cat "$tmp/hermes/config.yaml")" = "${want%$'\n'}" ]
[ "$(cat "$tmp/hermes/profiles/p1/config.yaml")" = "${want%$'\n'}" ]
grep -qx '  host: example.org' "$tmp/hermes/config.yaml"
jq -e '.launch == {"multiplexer": "orca"} and .multiplexer_blocked == true and (has("host_blocked") | not) and .title == "x"' "$d/runs/t_1/run.json" >/dev/null
jq -e '. == {"launch": {"multiplexer": "herdr-core"}}' "$d/intake/t_2/launch.json" >/dev/null
jq -e '. == {"kind": "analysis", "multiplexer": "orca"}' "$d/workspaces/w.json" >/dev/null
jq -e '.comments[0].body == "muster links: {\"card\": \"t_00000001\", \"multiplexer\": \"orca\"}" and .comments[1].body == "a host: orca note" and .id == "t_00000001"' "$d/ledger/muster/t_00000001.json" >/dev/null
jq -e '. == {"card": "t_00000001", "multiplexer": "orca"}' "$card" >/dev/null
jq -e '.sessions == [{"multiplexer": "orca", "pane": "p1"}, {"launch": {"multiplexer": "herdr-core"}, "multiplexer_blocked": true}] and .orchestrator == {"multiplexer": "orca", "role": "orchestrator"} and .step == "coder"' "$d/runs/t_3/pipeline.json" >/dev/null
jq -e '. == {"id": "r1", "run": {"multiplexer": "orca", "card": "t_3"}, "status": "open"}' "$d/decisions/r1.json" >/dev/null
jq -e '. == {"id": "r2", "run": {"multiplexer": "herdr-core"}, "status": "done"}' "$d/decisions/archive/r2.json" >/dev/null
jq -e '.run == {"multiplexer": "herdr"}' "$d/decisions/r3.json" >/dev/null
MUSTER_HOME="$tmp/home2" HERMES_HOME="$tmp/hermes" bash scripts/renames/host.sh >/dev/null 2>&1
[ "$(cat "$tmp/home2/config.toml")" = "$(printf '\tmultiplexer = "x"\n  multiplexer = "orca"')" ]
[ "$(cat "$d/runs/t_0/run.json")" = '{bad' ]
rc=0; MUSTER_HOME="$tmp/home" HERMES_HOME="$tmp/hermes" bash scripts/renames/host.sh "$tmp/nope" >/dev/null 2>&1 || rc=$?
[ "$rc" -eq 2 ]
echo "host.test.sh: OK"
