#!/usr/bin/env bash
# One-time rewrite for the rename of the engine's "ledger" to the files backend and the run card (docs/decisions/2026-12-04-glossary-renames.md, step 8).
# Usage: bash scripts/renames/ledger.sh
# In each muster data root, the folder above runs/: standalone muster (${MUSTER_HOME:-~/.muster}/data), a Hermes-installed
# muster (${HERMES_HOME:-~/.hermes}/plugin-data/muster) and each Hermes profile (${HERMES_HOME:-~/.hermes}/profiles/*/plugin-data/muster;
# a profile is its own Hermes home), it does two things:
#   (a) moves the folder ledger/ to cards/. When cards/ exists already, it moves each ledger/<board>/<file> that is not there yet
#       and removes the empty folders; it never overwrites a file.
#   (b) renames the key "ledger" to "run_card" at the top of the object in each of these JSON files (a *.lock is skipped):
#       the requests decisions/*.json and the archived requests decisions/archive/*.json;
#       the conversations runs/*/conversation.json (one reference object per file);
#       the untold release notices release/untold/*.json.
#       No other saved file holds the key (checked on 5 December 2026: not run.json, launch.json, pipeline.json, the hold records).
# A JSON file it cannot read or parse is reported on stderr and skipped; a failed write stops the script. It prints one line for each thing changed.
# Run it while no muster run works: it takes no lock. Safe to run twice.
set -euo pipefail
hh="${HERMES_HOME:-$HOME/.hermes}"
for root in "${MUSTER_HOME:-$HOME/.muster}/data" "$hh/plugin-data/muster" "$hh"/profiles/*/plugin-data/muster; do
  [ -d "$root" ] || continue
  python3 - "$root" <<'PY'
import contextlib, glob, json, os, sys
root = sys.argv[1]
old, new = os.path.join(root, "ledger"), os.path.join(root, "cards")
if os.path.isdir(old):
    if not os.path.exists(new):
        os.rename(old, new)
        print("moved", old, "to", new)
    else:
        for board in sorted(os.listdir(old)):
            src = os.path.join(old, board)
            if not os.path.isdir(src):
                continue
            os.makedirs(os.path.join(new, board), exist_ok=True)
            for name in sorted(os.listdir(src)):
                dst = os.path.join(new, board, name)
                if not os.path.exists(dst):
                    os.rename(os.path.join(src, name), dst)
                    print("moved", os.path.join(src, name), "to", dst)
            with contextlib.suppress(OSError):
                os.rmdir(src)
        try:
            os.rmdir(old)
        except OSError:
            print("left %s: its files are already in %s; compare and remove it by hand" % (old, new), file=sys.stderr)
for pattern in ("decisions/*.json", "decisions/archive/*.json", "runs/*/conversation.json", "release/untold/*.json"):
    for p in sorted(glob.glob(os.path.join(root, pattern))):
        try:
            with open(p) as f:
                data = json.load(f)
        except (OSError, ValueError) as e:
            print("skipped %s: %s" % (p, e), file=sys.stderr)
            continue
        if isinstance(data, dict) and "ledger" in data:
            data = {("run_card" if k == "ledger" else k): v for k, v in data.items()}
            with open(p + ".tmp", "w") as out:
                out.write(json.dumps(data))
                out.flush()
                os.fsync(out.fileno())
            os.replace(p + ".tmp", p)
            print("renamed the key in", p)
PY
done
