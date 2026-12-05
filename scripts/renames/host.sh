#!/usr/bin/env bash
# One-time rewrite for the rename of "host" to "multiplexer" (docs/decisions/2026-12-04-glossary-renames.md, step 7).
# Usage: bash scripts/renames/host.sh [repository ...]
# It renames:
# - the setting: the line "host = ..." of ${MUSTER_HOME:-~/.muster}/config.toml, and the key "host:" of
#   ${HERMES_HOME:-~/.hermes}/config.yaml and of each profile's config.yaml (profiles/*/config.yaml), only as a
#   block-style line directly under plugins: entries: muster: settings: (any other shape is left alone);
# - in each data root (${MUSTER_HOME:-~/.muster}/data, ${HERMES_HOME:-~/.hermes}/plugin-data/muster and
#   ${HERMES_HOME:-~/.hermes}/profiles/*/plugin-data/muster): the keys "host" and "host_blocked" of runs/*/run.json,
#   intake/*/launch.json and workspaces/*.json, at the top and inside "launch";
# - the keys of each run's runs/*/pipeline.json: "host" and "host_blocked" of every record of "sessions" and of the
#   "orchestrator" record, at the top and inside "launch";
# - the key "host" of the "run" object of each saved decision request (decisions/*.json and decisions/archive/*.json);
# - the key "host" of each "muster links:" comment on the files backend's cards (ledger/<board>/*.json, or
#   cards/<board>/*.json);
# - the key "host" of muster-card.json in the git folder of each worktree of each given repository.
# Every saved file muster writes with these keys is covered: run.json (launcher, adhoc, runs), intake launch.json,
# pipeline.json (sessions, orchestrator), decisions requests (decisions.py create and its archive), workspaces
# (cleanup.open_one), the links comments and muster-card.json. A record that already has the new key (muster wrote it
# before this ran) keeps its value and loses the old key.
# A JSON file it cannot read or parse is reported on stderr and skipped; a failed write stops the script. A
# repository that is not a directory stops the script (exit 2) before anything changes.
# The cards of a Hermes backend are not rewritten (their links are in Hermes's own database): finish or clean up
# those runs before the merge.
# Run it while no muster run works: it takes no lock. Safe to run twice.
set -euo pipefail
for repo in "$@"; do
  [ -d "$repo" ] || { echo "host.sh: no such repository: $repo" >&2; exit 2; }
done
hh="${HERMES_HOME:-$HOME/.hermes}"

rewrite() {  # rewrite <file> <python program reading stdin, writing stdout>: a text file, changed in place
  local tmp
  tmp=$(mktemp "${TMPDIR:-/tmp}/host.XXXXXX")
  python3 -c "$2" < "$1" > "$tmp"
  if ! cmp -s "$1" "$tmp"; then
    cat "$tmp" > "$1"
    echo "renamed the setting in $1"
  fi
  rm -f "$tmp"
}

toml=${MUSTER_HOME:-$HOME/.muster}/config.toml
if [ -f "$toml" ]; then
  rewrite "$toml" 'import re, sys
sys.stdout.write(re.sub(r"^([ \t]*)host(?=[ \t]*=)", r"\1multiplexer", sys.stdin.read(), flags=re.M))'
fi
for yaml in "$hh/config.yaml" "$hh"/profiles/*/config.yaml; do
  [ -f "$yaml" ] || continue
  rewrite "$yaml" 'import re, sys
path, want = [], ["plugins", "entries", "muster", "settings"]
for line in sys.stdin.read().splitlines(keepends=True):
    m = re.match(r"( *)([A-Za-z_][\w-]*):(.*)", line)
    if m:
        indent = len(m.group(1))
        while path and path[-1][0] >= indent:
            path.pop()
        if m.group(2) == "host" and [k for _, k in path] == want:
            line = m.group(1) + "multiplexer" + line[len(m.group(1)) + 4:]
        if not m.group(3).split("#")[0].strip():  # a key with no value on its line opens a mapping
            path.append((indent, m.group(2)))
    elif line.strip() and not line.lstrip().startswith("#"):
        indent = len(line) - len(line.lstrip(" "))
        while path and path[-1][0] >= indent:
            path.pop()
    sys.stdout.write(line)'
done

for root in "${MUSTER_HOME:-$HOME/.muster}/data" "$hh/plugin-data/muster" "$hh"/profiles/*/plugin-data/muster; do
  [ -d "$root" ] || continue
  python3 - "$root" <<'PY'
import glob, json, os, sys

PREFIX = "muster links:"  # core.LINKS_PREFIX
root = sys.argv[1]


def load(p):
    try:
        return json.load(open(p))
    except (OSError, ValueError) as e:
        print("skipped %s: %s" % (p, e), file=sys.stderr)


def save(p, data):
    with open(p + ".tmp", "w") as out:
        out.write(json.dumps(data))
    os.replace(p + ".tmp", p)
    print("renamed the keys in", p)


def rename(d):
    changed = False
    for old, new in (("host", "multiplexer"), ("host_blocked", "multiplexer_blocked")):
        if isinstance(d, dict) and old in d:
            value = d.pop(old)
            d.setdefault(new, value)
            changed = True
    return changed


for pattern in ("runs/*/run.json", "intake/*/launch.json", "workspaces/*.json"):
    for p in sorted(glob.glob(os.path.join(root, pattern))):
        rec = load(p)
        if isinstance(rec, dict) and (rename(rec) | rename(rec.get("launch"))):
            save(p, rec)
for p in sorted(glob.glob(os.path.join(root, "runs/*/pipeline.json"))):
    state = load(p)
    if isinstance(state, dict):
        sessions = state.get("sessions")
        recs = [*(sessions if isinstance(sessions, list) else []), state.get("orchestrator")]
        if any([rename(rec) | rename(rec.get("launch") if isinstance(rec, dict) else None) for rec in recs]):
            save(p, state)
for pattern in ("decisions/*.json", "decisions/archive/*.json"):
    for p in sorted(glob.glob(os.path.join(root, pattern))):
        req = load(p)
        if isinstance(req, dict) and rename(req.get("run")):
            save(p, req)
for pattern in ("ledger/*/*.json", "cards/*/*.json"):
    for p in sorted(glob.glob(os.path.join(root, pattern))):
        card = load(p)
        changed = False
        for comment in (card.get("comments") or []) if isinstance(card, dict) else []:
            body = comment.get("body") if isinstance(comment, dict) else None
            if not (isinstance(body, str) and body.startswith(PREFIX)):
                continue
            rest = body[len(PREFIX):]
            try:
                link = json.loads(rest)
            except ValueError:
                continue
            if isinstance(link, dict) and "host" in link:
                link.setdefault("multiplexer", link.pop("host"))
                comment["body"] = PREFIX + rest[:len(rest) - len(rest.lstrip())] + json.dumps(link)
                changed = True
        if changed:
            save(p, card)
PY
done

for repo in "$@"; do
  git -C "$repo" worktree list --porcelain | sed -n 's/^worktree //p' | while IFS= read -r wt; do
    gd=$(git -C "$wt" rev-parse --absolute-git-dir 2>/dev/null) || continue
    [ -f "$gd/muster-card.json" ] || continue
    python3 - "$gd/muster-card.json" <<'PY'
import json, os, sys
p = sys.argv[1]
try:
    link = json.load(open(p))
except (OSError, ValueError) as e:
    link = None
    print("skipped %s: %s" % (p, e), file=sys.stderr)
if isinstance(link, dict) and "host" in link:
    link.setdefault("multiplexer", link.pop("host"))
    with open(p + ".tmp", "w") as out:
        out.write(json.dumps(link))
    os.replace(p + ".tmp", p)
    print("renamed the key in", p)
PY
  done
done
